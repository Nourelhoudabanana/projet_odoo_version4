from odoo import models, fields, api, _
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Champs calculés pour le suivi des paiements
    paid_amount = fields.Float(
        string="Montant Payé",
        compute="_compute_payment_info",
        store=True
    )
    
    remaining_amount = fields.Float(
        string="Reste à payer",
        compute="_compute_payment_info",
        store=True
    )
    
    payment_percentage = fields.Float(
        string="Pourcentage payé",
        compute="_compute_payment_info",
        store=True
    )
    
    payment_state_display = fields.Selection([
        ('not_paid', 'Impayée'),
        ('partial', 'Partiellement payée'),
        ('paid', 'Payée'),
    ], string="État Paiement", compute="_compute_payment_info", store=True)
    
    is_late = fields.Boolean(
        string="En Retard",
        compute="_compute_late_info",
        store=True
    )
    
    late_days = fields.Integer(
        string="Jours de Retard",
        compute="_compute_late_info",
        store=True
    )
    
    payment_ids = fields.Many2many(
        'account.payment',
        string='Paiements liés',
        compute='_compute_payment_ids',
        store=True
    )

    @api.depends('amount_total', 'amount_residual')
    def _compute_payment_info(self):
        for invoice in self:
            if invoice.move_type == 'out_invoice':
                invoice.paid_amount = invoice.amount_total - invoice.amount_residual
                invoice.remaining_amount = invoice.amount_residual
                
                if invoice.remaining_amount <= 0:
                    invoice.payment_state_display = 'paid'
                    invoice.payment_percentage = 100
                elif invoice.paid_amount > 0:
                    invoice.payment_state_display = 'partial'
                    invoice.payment_percentage = (invoice.paid_amount / invoice.amount_total) * 100 if invoice.amount_total > 0 else 0
                else:
                    invoice.payment_state_display = 'not_paid'
                    invoice.payment_percentage = 0
            else:
                invoice.paid_amount = 0
                invoice.remaining_amount = invoice.amount_total
                invoice.payment_percentage = 0
                invoice.payment_state_display = 'not_paid'

    @api.depends('invoice_date_due', 'amount_residual', 'move_type')
    def _compute_late_info(self):
        today = date.today()
        for invoice in self:
            if invoice.move_type == 'out_invoice' and invoice.invoice_date_due and invoice.amount_residual > 0:
                invoice.is_late = invoice.invoice_date_due < today
                if invoice.is_late:
                    invoice.late_days = (today - invoice.invoice_date_due).days
                else:
                    invoice.late_days = 0
            else:
                invoice.is_late = False
                invoice.late_days = 0

    @api.depends('name')
    def _compute_payment_ids(self):
        for invoice in self:
            # Chercher les paiements liés à cette facture via les écritures comptables
            payments = self.env['account.payment'].search([
                ('partner_id', '=', invoice.partner_id.id),
                ('partner_type', '=', 'customer'),
                ('state', '=', 'posted')
            ])
            invoice.payment_ids = [(6, 0, payments.ids)]

    def action_update_payment_state(self):
        """Met à jour l'état des paiements"""
        for invoice in self:
            invoice._compute_payment_info()
            invoice._compute_late_info()
        return True

    def action_view_payments(self):
        """Voir les paiements liés à cette facture"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Paiements liés',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.partner_id.id), ('partner_type', '=', 'customer')],
            'target': 'current',
        }

    def action_send_reminder(self):
        """Envoyer un rappel de paiement"""
        template = self.env.ref('account.email_template_edi_invoice_reminder', False)
        if template:
            template.send_mail(self.id, force_send=True)
        return True

    # ========== MÉTHODES DE RAFRAÎCHISSEMENT DU DASHBOARD ==========

    def action_post(self):
        """Après validation d'une facture"""
        result = super().action_post()
        self._refresh_dashboard()
        return result

    def button_cancel(self):
        """Après annulation d'une facture"""
        result = super().button_cancel()
        self._refresh_dashboard()
        return result

    def _refresh_dashboard(self):
        """Rafraîchir le dashboard après modification d'une facture"""
        try:
            # Rafraîchir le dashboard
            dashboard = self.env['finance.dashboard'].search([], limit=1)
            if dashboard:
                dashboard._compute_all()
                # Forcer l'invalidation du cache
                dashboard.invalidate_recordset()
                _logger.info("Dashboard rafraîchi après modification facture")
            
            # Rafraîchir également les soldes clients
            balances = self.env['client.balance'].search([])
            if balances:
                for balance in balances:
                    balance._compute_balance()
                _logger.info("Soldes clients rafraîchis")
            
            # Rafraîchir les ventes par client
            self.env['client.sales'].refresh_data()
            
            # Rafraîchir l'historique des transactions
            self.env['transaction.history'].refresh_history()
            
            # Rafraîchir les alertes
            self.env['scheduled.actions'].check_overdue_invoices_daily()
            
        except Exception as e:
            _logger.error(f"Erreur refresh dashboard depuis facture: {e}")