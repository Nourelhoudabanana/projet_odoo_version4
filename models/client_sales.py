from odoo import models, fields, api, _
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class ClientSales(models.Model):
    _name = 'client.sales'
    _description = 'Ventes par client'
    _rec_name = 'client_name'
    _order = 'client_name asc'

    client_id = fields.Many2one('res.partner', string="Client", required=True)
    client_name = fields.Char(string="Client", related='client_id.name', store=True)
    
    total_achats_ttc = fields.Float(string="Total TTC", compute="_compute_stats")
    total_achats_ht = fields.Float(string="Total HT", compute="_compute_stats")
    total_paye = fields.Float(string="Total payé", compute="_compute_stats")
    reste_a_payer = fields.Float(string="Reste à payer", compute="_compute_stats")
    nombre_factures = fields.Integer(string="Nombre factures", compute="_compute_stats")
    nombre_factures_payees = fields.Integer(string="Factures payées", compute="_compute_stats")
    nombre_factures_impayees = fields.Integer(string="Factures impayées", compute="_compute_stats")
    derniere_facture_date = fields.Date(string="Dernière facture", compute="_compute_stats")
    
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

    @api.model
    def _auto_init(self):
        """Crée automatiquement les enregistrements lors de l'installation"""
        self.refresh_data()
        return super()._auto_init()

    @api.model
    def refresh_data(self):
        """Crée ou met à jour tous les enregistrements"""
        try:
            # Récupérer tous les clients qui ont des factures
            all_invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice')
            ])
            
            client_ids = set()
            for inv in all_invoices:
                if inv.partner_id:
                    client_ids.add(inv.partner_id.id)
            
            # Supprimer les anciens et recréer
            self.search([]).unlink()
            for client_id in client_ids:
                self.create({'client_id': client_id})
            
            # Recalculer
            for record in self.search([]):
                record._compute_stats()
            
            return True
        except Exception as e:
            _logger.error(f"Erreur: {e}")
            return False

    @api.depends('client_id')
    def _compute_stats(self):
        for record in self:
            if not record.client_id:
                continue
            
            invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', record.client_id.id)
            ])
            
            total_ttc = sum(invoices.mapped('amount_total'))
            total_residual = sum(invoices.mapped('amount_residual'))
            total_paid = total_ttc - total_residual
            
            paid_invoices = invoices.filtered(lambda i: i.amount_residual <= 0)
            unpaid_invoices = invoices.filtered(lambda i: i.amount_residual > 0)
            
            last_invoice_date = False
            if invoices:
                dates = invoices.filtered(lambda i: i.invoice_date).mapped('invoice_date')
                if dates:
                    last_invoice_date = max(dates)
            
            record.total_achats_ttc = total_ttc
            record.total_achats_ht = sum(invoices.mapped('amount_untaxed'))
            record.total_paye = total_paid
            record.reste_a_payer = total_residual
            record.nombre_factures = len(invoices)
            record.nombre_factures_payees = len(paid_invoices)
            record.nombre_factures_impayees = len(unpaid_invoices)
            record.derniere_facture_date = last_invoice_date

    def action_view_client_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Factures - {self.client_name}',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', self.client_id.id)
            ],
            'target': 'current',
        }


class AccountMoveInherit(models.Model):
    _inherit = 'account.move'
    
    def action_post(self):
        result = super().action_post()
        self.env['client.sales'].refresh_data()
        return result


class AccountPaymentInherit(models.Model):
    _inherit = 'account.payment'
    
    def action_post(self):
        result = super().action_post()
        self.env['client.sales'].refresh_data()
        return result