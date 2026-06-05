from odoo import models, fields, api, _
from datetime import date
import logging

_logger = logging.getLogger(__name__)


class TransactionHistory(models.Model):
    _name = 'transaction.history'
    _description = 'Historique des transactions'
    _order = 'date desc, id desc'
    _rec_name = 'reference'

    date = fields.Date(string="Date")
    type = fields.Selection([
        ('encaissement', 'Encaissement'),
        ('decaissement', 'Décaissement'),
    ], string="Type")
    reference = fields.Char(string="Référence")
    partner_id = fields.Many2one('res.partner', string="Client/Fournisseur")
    amount = fields.Float(string="Montant")
    payment_method = fields.Char(string="Mode de paiement")
    payment_id = fields.Integer(string="ID Paiement")

    @api.model
    def refresh_history(self):
        """Rafraîchit l'historique depuis tous les paiements"""
        try:
            # Supprimer l'ancien historique
            self.search([]).unlink()
            
            # Récupérer tous les paiements
            payments = self.env['account.payment'].search([])
            
            for payment in payments:
                # Déterminer le type
                transaction_type = 'encaissement' if payment.partner_type == 'customer' else 'decaissement'
                
                # Mode de paiement
                method_name = ''
                if payment.payment_method_line_id:
                    method_name = payment.payment_method_line_id.name
                
                # Créer l'enregistrement
                self.create({
                    'date': payment.date or date.today(),
                    'type': transaction_type,
                    'reference': payment.name or payment.payment_reference or f"PAY-{payment.id}",
                    'partner_id': payment.partner_id.id if payment.partner_id else False,
                    'amount': payment.amount,
                    'payment_method': method_name,
                    'payment_id': payment.id,
                })
            
            _logger.info(f"Historique mis à jour: {len(payments)} transactions")
            return True
            
        except Exception as e:
            _logger.error(f"Erreur refresh_history: {e}")
            return False

    def action_view_source(self):
        """Voir le paiement source"""
        if self.payment_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Paiement',
                'res_model': 'account.payment',
                'res_id': self.payment_id,
                'view_mode': 'form',
                'target': 'current',
            }
        return True