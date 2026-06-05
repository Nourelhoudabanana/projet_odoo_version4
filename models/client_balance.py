from odoo import models, fields, api, _
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class ClientBalance(models.Model):
    _name = 'client.balance'
    _description = 'Solde par client'
    _rec_name = 'client_name'

    client_id = fields.Many2one('res.partner', string="Client", required=True)
    client_name = fields.Char(string="Nom du client", related='client_id.name', store=True)
    balance = fields.Float(string="Solde dû", compute="_compute_balance", store=False)
    overdue_amount = fields.Float(string="Montant en retard", compute="_compute_balance", store=False)
    last_payment_date = fields.Date(string="Dernier paiement", compute="_compute_balance", store=False)
    invoice_count = fields.Integer(string="Nb factures", compute="_compute_balance", store=False)

    @api.depends('client_id')
    def _compute_balance(self):
        """Calcule le solde en temps réel pour chaque client"""
        today = date.today()
        
        for record in self:
            if not record.client_id:
                record.balance = 0
                record.overdue_amount = 0
                record.invoice_count = 0
                record.last_payment_date = False
                continue
            
            # Récupérer TOUTES les factures du client (sans filtre d'état)
            invoices = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('partner_id', '=', record.client_id.id)
            ])
            
            # Calculer le solde total (montant résiduel)
            total_balance = 0
            total_overdue = 0
            
            for inv in invoices:
                # Montant restant à payer
                remaining = inv.amount_residual
                total_balance += remaining
                
                # Vérifier si la facture est en retard
                if inv.invoice_date_due and inv.invoice_date_due < today and remaining > 0:
                    total_overdue += remaining
            
            # Dernier paiement
            last_payment = self.env['account.payment'].search([
                ('partner_id', '=', record.client_id.id),
                ('partner_type', '=', 'customer'),
                ('state', '=', 'posted')
            ], order='date desc', limit=1)
            
            record.balance = total_balance
            record.overdue_amount = total_overdue
            record.invoice_count = len(invoices)
            record.last_payment_date = last_payment.date if last_payment else False

    def action_view_invoices(self):
        """Affiche toutes les factures du client"""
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


class AccountPaymentInherit(models.Model):
    _inherit = 'account.payment'
    
    def action_post(self):
        """Après validation d'un paiement, forcer le recalcul"""
        result = super().action_post()
        # Forcer le recalcul des champs compute
        self.env['client.balance'].search([])._compute_balance()
        return result
    
    def action_cancel(self):
        """Après annulation d'un paiement, forcer le recalcul"""
        result = super().action_cancel()
        self.env['client.balance'].search([])._compute_balance()
        return result


class AccountMoveInherit(models.Model):
    _inherit = 'account.move'
    
    def action_post(self):
        """Après validation d'une facture, forcer le recalcul"""
        result = super().action_post()
        self.env['client.balance'].search([])._compute_balance()
        return result
    
    def button_cancel(self):
        """Après annulation d'une facture, forcer le recalcul"""
        result = super().button_cancel()
        self.env['client.balance'].search([])._compute_balance()
        return result