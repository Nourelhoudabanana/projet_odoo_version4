from odoo import models, fields, api, _
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class CashFlow(models.Model):
    _name = "finance.cash.flow"
    _description = "Flux de Trésorerie"
    _order = "date desc, id desc"
    _rec_name = "reference"

    date = fields.Date(string="Date", required=True, default=fields.Date.today)
    reference = fields.Char(string="Référence", required=True)
    partner_id = fields.Many2one('res.partner', string="Client/Fournisseur")
    type = fields.Selection([
        ('encaissement', '💰 Encaissement'),
        ('decaissement', '📤 Décaissement'),
    ], string="Type", required=True)
    amount = fields.Monetary(string="Montant", required=True, currency_field='currency_id')
    balance = fields.Monetary(string="Solde cumulé", compute="_compute_balance", store=True, currency_field='currency_id')
    payment_id = fields.Many2one('account.payment', string="Paiement source", ondelete='cascade')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

    @api.depends('date', 'amount', 'type')
    def _compute_balance(self):
        """Calcule le solde cumulé chronologiquement"""
        balance = 0
        # Récupérer tous les enregistrements triés par date croissante
        records = self.search([], order='date asc, id asc')
        for record in records:
            if record.type == 'encaissement':
                balance += record.amount
            else:
                balance -= record.amount
            record.balance = balance

    @api.model
    def refresh_flow(self):
        """Remplit le flux avec tous les paiements existants"""
        try:
            # Supprimer l'ancien flux
            self.search([]).unlink()
            
            # Récupérer tous les paiements validés
            payments = self.env['account.payment'].search([('state', '=', 'posted')])
            
            for payment in payments:
                # Déterminer le type
                transaction_type = 'encaissement' if payment.partner_type == 'customer' else 'decaissement'
                
                # Créer l'enregistrement
                self.create({
                    'date': payment.date or date.today(),
                    'reference': payment.name or payment.payment_reference or f"PAY-{payment.id}",
                    'partner_id': payment.partner_id.id if payment.partner_id else False,
                    'type': transaction_type,
                    'amount': payment.amount,
                    'payment_id': payment.id,
                })
            
            # Recalculer les soldes dans l'ordre chronologique
            for record in self.search([], order='date asc, id asc'):
                record._compute_balance()
            
            _logger.info(f"Flux de trésorerie mis à jour: {len(payments)} mouvements")
            return True
            
        except Exception as e:
            _logger.error(f"Erreur refresh_flow: {e}")
            return False

    def action_view_payment(self):
        """Voir le paiement source"""
        self.ensure_one()
        if self.payment_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Paiement',
                'res_model': 'account.payment',
                'res_id': self.payment_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return True