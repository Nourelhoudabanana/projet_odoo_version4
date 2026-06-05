from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class FinanceReconciliation(models.Model):
    _name = 'finance.reconciliation'
    _description = 'Rapprochement des paiements avec factures'
    _rec_name = 'name'
    _order = 'date desc'

    name = fields.Char(string="Référence", default=lambda self: _('New'), required=True)
    date = fields.Date(string="Date", default=fields.Date.today, required=True)
    
    # ========== CHAMPS DE COMPATIBILITÉ ==========
    encaissement_id = fields.Many2one('account.payment', 
                                       string="Encaissement",
                                       help="Champ de compatibilité")
    
    supplier_payment_id = fields.Many2one('account.payment',
                                           string="Paiement Fournisseur",
                                           help="Champ de compatibilité")
    
    reconciled_amount = fields.Monetary(string="Montant rapproché",
                                        currency_field='currency_id',
                                        help="Champ de compatibilité")
    
    # ========== CHAMPS NORMAUX (non obligatoires pour la compatibilité) ==========
    payment_id = fields.Many2one('account.payment', 
                                 string="Paiement", 
                                 help="Paiement client à rapprocher",
                                 domain=[('partner_type', '=', 'customer'), ('state', '=', 'posted')])
    
    invoice_id = fields.Many2one('account.move', 
                                 string="Facture", 
                                 help="Facture à rapprocher",
                                 domain=[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')])
    
    amount = fields.Monetary(string="Montant", currency_field='currency_id')
    
    remaining_on_invoice = fields.Monetary(string="Reste sur facture", compute='_compute_remaining', currency_field='currency_id')
    remaining_on_payment = fields.Monetary(string="Reste sur paiement", compute='_compute_remaining', currency_field='currency_id')
    
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('done', 'Rapproché'),
        ('cancelled', 'Annulé'),
    ], string="État", default='draft', required=True)
    
    user_id = fields.Many2one('res.users', string="Utilisateur", default=lambda self: self.env.user)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

    # ========== MÉTHODES DE SYNCHRONISATION ==========
    @api.onchange('encaissement_id')
    def _onchange_encaissement_id(self):
        """Synchronise encaissement_id avec payment_id"""
        if self.encaissement_id:
            self.payment_id = self.encaissement_id

    @api.onchange('supplier_payment_id')
    def _onchange_supplier_payment_id(self):
        """Synchronise supplier_payment_id avec payment_id"""
        if self.supplier_payment_id:
            self.payment_id = self.supplier_payment_id

    @api.onchange('reconciled_amount')
    def _onchange_reconciled_amount(self):
        """Synchronise reconciled_amount avec amount"""
        if self.reconciled_amount:
            self.amount = self.reconciled_amount

    @api.onchange('payment_id')
    def _onchange_payment_id(self):
        """Synchronise payment_id avec encaissement_id"""
        if self.payment_id:
            self.encaissement_id = self.payment_id
            self.supplier_payment_id = self.payment_id

    @api.onchange('amount')
    def _onchange_amount(self):
        """Synchronise amount avec reconciled_amount"""
        if self.amount:
            self.reconciled_amount = self.amount

    @api.depends('invoice_id', 'payment_id')
    def _compute_remaining(self):
        for rec in self:
            rec.remaining_on_invoice = rec.invoice_id.amount_residual if rec.invoice_id else 0
            rec.remaining_on_payment = rec.payment_id.amount if rec.payment_id else 0

    @api.constrains('payment_id', 'invoice_id')
    def _check_same_partner(self):
        for rec in self:
            if rec.payment_id and rec.invoice_id:
                if rec.payment_id.partner_id != rec.invoice_id.partner_id:
                    raise ValidationError(_("Le paiement et la facture doivent concerner le même client"))

    @api.constrains('amount')
    def _check_amount(self):
        for rec in self:
            if rec.amount:
                if rec.amount <= 0:
                    raise ValidationError(_("Le montant doit être supérieur à 0"))
                if rec.invoice_id and rec.amount > rec.invoice_id.amount_residual:
                    raise ValidationError(_("Le montant dépasse le reste à payer de la facture"))
                if rec.payment_id and rec.amount > rec.payment_id.amount:
                    raise ValidationError(_("Le montant dépasse le montant du paiement"))

    @api.constrains('payment_id', 'amount')
    def _check_total_reconciled(self):
        """Vérifie que le total rapproché ne dépasse pas le montant du paiement"""
        for rec in self:
            if rec.payment_id and rec.amount and rec.state == 'done':
                total_reconciled = sum(self.search([
                    ('payment_id', '=', rec.payment_id.id),
                    ('state', '=', 'done'),
                    ('id', '!=', rec.id)
                ]).mapped('amount'))
                
                if total_reconciled + rec.amount > rec.payment_id.amount:
                    raise ValidationError(_(
                        f"⚠️ Le montant total rapproché ({total_reconciled + rec.amount:,.2f} €) "
                        f"dépasse le montant du paiement ({rec.payment_id.amount:,.2f} €)"
                    ))

    @api.model
    def create(self, vals):
        # Gérer les noms de champs de compatibilité
        if vals.get('encaissement_id') and not vals.get('payment_id'):
            vals['payment_id'] = vals['encaissement_id']
        if vals.get('supplier_payment_id') and not vals.get('payment_id'):
            vals['payment_id'] = vals['supplier_payment_id']
        if vals.get('reconciled_amount') and not vals.get('amount'):
            vals['amount'] = vals['reconciled_amount']
        
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('finance.reconciliation') or _('New')
        return super(FinanceReconciliation, self).create(vals)

    def write(self, vals):
        # Gérer les noms de champs de compatibilité
        if vals.get('encaissement_id') and not vals.get('payment_id'):
            vals['payment_id'] = vals['encaissement_id']
        if vals.get('supplier_payment_id') and not vals.get('payment_id'):
            vals['payment_id'] = vals['supplier_payment_id']
        if vals.get('reconciled_amount') and not vals.get('amount'):
            vals['amount'] = vals['reconciled_amount']
        return super(FinanceReconciliation, self).write(vals)

    def action_reconcile(self):
        """Effectue le rapprochement"""
        for rec in self:
            if not rec.payment_id:
                raise UserError(_("Veuillez sélectionner un paiement"))
            if not rec.invoice_id:
                raise UserError(_("Veuillez sélectionner une facture"))
            if not rec.amount or rec.amount <= 0:
                raise UserError(_("Veuillez entrer un montant valide"))
            
            if rec.state != 'draft':
                raise UserError(_("Seuls les brouillons peuvent être rapprochés"))
            
            rec._check_total_reconciled()
            rec.state = 'done'
            
            try:
                self.env['transaction.history'].refresh_history()
                self.env['client.balance'].search([])._compute_balance()
                self.env['finance.cash.flow'].refresh_flow()
            except Exception as e:
                _logger.error(f"Erreur mise à jour après rapprochement: {e}")
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Rapprochements',
            'res_model': 'finance.reconciliation',
            'view_mode': 'list',
            'target': 'current',
        }

    def action_cancel(self):
        self.state = 'cancelled'
        return True

    def action_view_payment(self):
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

    def action_view_invoice(self):
        self.ensure_one()
        if self.invoice_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Facture',
                'res_model': 'account.move',
                'res_id': self.invoice_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return True