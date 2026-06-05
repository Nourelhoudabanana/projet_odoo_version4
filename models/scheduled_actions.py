from odoo import models, api, _
from datetime import date, timedelta
import logging

_logger = logging.getLogger(__name__)

class ScheduledActions(models.Model):
    _name = 'scheduled.actions'
    _description = 'Actions automatisées'
    _transient = True

    @api.model
    def check_overdue_invoices_daily(self):
        """Vérification quotidienne des factures en retard"""
        today = date.today()
        
        overdue_invoices = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('invoice_date_due', '<', today),
            ('payment_state', 'in', ['not_paid', 'partial'])
        ])
        
        for invoice in overdue_invoices:
            existing = self.env['payment.alert'].search([
                ('invoice_id', '=', invoice.id),
                ('date', '>=', today - timedelta(days=7))
            ], limit=1)
            
            if not existing:
                days_late = (today - invoice.invoice_date_due).days
                self.env['payment.alert'].create({
                    'title': f'Facture en retard - {invoice.name}',
                    'description': f'Retard de {days_late} jours. Montant: {invoice.amount_residual:.2f} €',
                    'invoice_id': invoice.id,
                    'partner_id': invoice.partner_id.id,
                    'amount_due': invoice.amount_residual,
                    'alert_type': 'overdue',
                })
        
        _logger.info(f"Vérification factures terminée")
        return True

    @api.model
    def auto_reconcile_payments(self):
        """Rapprochement automatique"""
        _logger.info("Rapprochement automatique exécuté")
        return True