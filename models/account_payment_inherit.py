from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class AccountPaymentInherit(models.Model):
    _inherit = 'account.payment'

    # ========== CHAMP DE COMPATIBILITÉ ==========
    payment_method = fields.Char(
        string='Mode de paiement',
        compute='_compute_payment_method',
        store=True
    )

    # ========== CHAMPS EXISTANTS ==========
    invoice_ids = fields.Many2many(
        'account.move',
        string='Factures liées',
        compute='_compute_invoice_info',
        store=True
    )
    
    invoice_count = fields.Integer(
        string='Nombre de factures',
        compute='_compute_invoice_info',
        store=True
    )
    
    check_number = fields.Char(string='Numéro de Chèque')
    bank_reference = fields.Char(string='Référence Bancaire')

    # ========== NOUVEAU CHAMP POUR COMPATIBILITÉ ==========
    reference = fields.Char(
        string='Référence',
        compute='_compute_reference',
        store=True,
        help="Champ de compatibilité pour les vues"
    )

    # ========== MÉTHODES ==========
    @api.depends('name', 'payment_reference')
    def _compute_reference(self):
        """Calcule la référence à partir du nom ou de la référence de paiement"""
        for payment in self:
            payment.reference = payment.name or payment.payment_reference or f"PAY-{payment.id}"

    @api.depends('payment_method_line_id')
    def _compute_payment_method(self):
        """Calcule le mode de paiement à partir de la ligne de méthode de paiement"""
        for payment in self:
            payment.payment_method = payment.payment_method_line_id.name if payment.payment_method_line_id else ''

    @api.depends('payment_reference', 'name', 'move_id')
    def _compute_invoice_info(self):
        """Calcule les factures liées à ce paiement"""
        for payment in self:
            invoice_ids = []
            if payment.move_id and payment.move_id.line_ids:
                for line in payment.move_id.line_ids:
                    if line.reconciled:
                        for match in line.matched_debit_ids:
                            move = match.debit_move_id.move_id
                            if move and move.move_type in ['out_invoice', 'out_refund', 'in_invoice', 'in_refund']:
                                if move.name:
                                    invoice_ids.append(move.id)
                        for match in line.matched_credit_ids:
                            move = match.credit_move_id.move_id
                            if move and move.move_type in ['out_invoice', 'out_refund', 'in_invoice', 'in_refund']:
                                if move.name:
                                    invoice_ids.append(move.id)
            
            payment.invoice_ids = [(6, 0, list(set(invoice_ids)))]
            payment.invoice_count = len(set(invoice_ids))

    # ========== DÉCLENCHEURS POUR HISTORIQUE ==========
    @api.model
    def create(self, vals):
        """Après création d'un paiement, mettre à jour l'historique"""
        record = super(AccountPaymentInherit, self).create(vals)
        try:
            self.env['transaction.history'].refresh_history()
            self._refresh_dashboard()
            _logger.info(f"Historique mis à jour après création du paiement {record.id}")
        except Exception as e:
            _logger.error(f"Erreur refresh historique (create): {e}")
        return record

    def write(self, vals):
        """Après modification, mettre à jour l'historique"""
        result = super(AccountPaymentInherit, self).write(vals)
        if vals.get('state') or vals.get('amount'):
            try:
                self.env['transaction.history'].refresh_history()
                self._refresh_dashboard()
                _logger.info("Historique mis à jour après modification")
            except Exception as e:
                _logger.error(f"Erreur refresh historique (write): {e}")
        return result

    def action_post(self):
        """Après validation, mettre à jour l'historique et le flux de trésorerie"""
        result = super().action_post()
        try:
            self.env['transaction.history'].refresh_history()
            self.env['finance.cash.flow'].refresh_flow()
            self._refresh_dashboard()
            _logger.info("Historique et flux mis à jour après validation")
        except Exception as e:
            _logger.error(f"Erreur refresh (action_post): {e}")
        return result

    def action_cancel(self):
        """Après annulation, mettre à jour l'historique"""
        result = super().action_cancel()
        try:
            self.env['transaction.history'].refresh_history()
            self._refresh_dashboard()
            _logger.info("Historique mis à jour après annulation")
        except Exception as e:
            _logger.error(f"Erreur refresh (action_cancel): {e}")
        return result

    def action_view_invoices(self):
        """Voir les factures liées"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Factures liées',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'target': 'current',
        }

    # ========== MÉTHODE DE RAFRAÎCHISSEMENT DU DASHBOARD ==========
    def _refresh_dashboard(self):
        """Rafraîchir le dashboard après modification d'un paiement"""
        try:
            # Rafraîchir le dashboard
            dashboard = self.env['finance.dashboard'].search([], limit=1)
            if dashboard:
                dashboard._compute_all()
                # Forcer l'invalidation du cache
                dashboard.invalidate_recordset()
                _logger.info("Dashboard rafraîchi avec succès")
            
            # Rafraîchir également les soldes clients
            balances = self.env['client.balance'].search([])
            if balances:
                for balance in balances:
                    balance._compute_balance()
                _logger.info("Soldes clients rafraîchis")
            
            # Rafraîchir les ventes par client
            self.env['client.sales'].refresh_data()
            
        except Exception as e:
            _logger.error(f"Erreur refresh dashboard: {e}")