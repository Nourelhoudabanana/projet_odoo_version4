from odoo import models, fields, api, _
from datetime import date, timedelta
import logging

_logger = logging.getLogger(__name__)


class FinanceDashboard(models.Model):
    _name = 'finance.dashboard'
    _description = 'Tableau de Bord Financier'
    _rec_name = 'name'

    name = fields.Char(default="Tableau de Bord Financier", readonly=True)

    # ─── Devise ────────────────────────────────────────────────────────────────
    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id,
    )

    # ─── KPIs principaux ───────────────────────────────────────────────────────
    total_encaissements  = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    encaissements_mois   = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    total_decaissements  = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    decaissements_mois   = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    tresorerie_nette     = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    total_creances       = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    creances_retard      = fields.Monetary(compute='_compute_all', currency_field='currency_id')
    taux_recouvrement    = fields.Float(compute='_compute_all', digits=(10, 1))
    taux_retard          = fields.Float(compute='_compute_all', digits=(10, 1))
    nb_factures_payees   = fields.Integer(compute='_compute_all')

    # ─── Blocs HTML ────────────────────────────────────────────────────────────
    top_clients_html            = fields.Html(compute='_compute_all', sanitize=False)
    encaissements_mensuels_html = fields.Html(compute='_compute_all', sanitize=False)
    alertes_html                = fields.Html(compute='_compute_all', sanitize=False)

    # ──────────────────────────────────────────────────────────────────────────
    # Méthode de calcul principale
    # ──────────────────────────────────────────────────────────────────────────
    @api.depends()
    def _compute_all(self):
        """Calcule tout en une seule méthode"""
        for rec in self:
            today = date.today()
            first_day_month = today.replace(day=1)

            # ═══════════════════════════════════════════════════════════════════
            # 1. ENCAISSEMENTS
            # ═══════════════════════════════════════════════════════════════════
            
            # Méthode 1: Paiements clients
            encaissements_payments = self.env['account.payment'].sudo().search([
                ('partner_type', '=', 'customer'),
                ('state', '=', 'posted'),
            ])
            total_encaissements_payments = sum(encaissements_payments.mapped('amount'))
            
            # Méthode 2: Écritures comptables
            encaissements_lines = self.env['account.move.line'].sudo().search([
                ('account_id.account_type', '=', 'asset_receivable'),
                ('credit', '>', 0),
                ('parent_state', '=', 'posted'),
            ])
            total_encaissements_lines = sum(encaissements_lines.mapped('credit'))
            
            # Choisir la source qui a des données
            if total_encaissements_payments > 0:
                rec.total_encaissements = total_encaissements_payments
                # Encaissements du mois
                enc_mois = encaissements_payments.filtered(lambda p: p.date and p.date >= first_day_month)
                rec.encaissements_mois = sum(enc_mois.mapped('amount'))
                _logger.info(f"Encaissements depuis account.payment: {rec.total_encaissements}")
            else:
                rec.total_encaissements = total_encaissements_lines
                # Encaissements du mois
                enc_mois = encaissements_lines.filtered(lambda l: l.date and l.date >= first_day_month)
                rec.encaissements_mois = sum(enc_mois.mapped('credit'))
                _logger.info(f"Encaissements depuis account.move.line: {rec.total_encaissements}")

            # ═══════════════════════════════════════════════════════════════════
            # 2. DECAISSEMENTS
            # ═══════════════════════════════════════════════════════════════════
            
            decaissements_payments = self.env['account.payment'].sudo().search([
                ('partner_type', '=', 'supplier'),
                ('state', '=', 'posted'),
            ])
            total_decaissements_payments = sum(decaissements_payments.mapped('amount'))
            
            decaissements_lines = self.env['account.move.line'].sudo().search([
                ('account_id.account_type', '=', 'liability_payable'),
                ('debit', '>', 0),
                ('parent_state', '=', 'posted'),
            ])
            total_decaissements_lines = sum(decaissements_lines.mapped('debit'))
            
            if total_decaissements_payments > 0:
                rec.total_decaissements = total_decaissements_payments
                dec_mois = decaissements_payments.filtered(lambda p: p.date and p.date >= first_day_month)
                rec.decaissements_mois = sum(dec_mois.mapped('amount'))
            else:
                rec.total_decaissements = total_decaissements_lines
                dec_mois = decaissements_lines.filtered(lambda l: l.date and l.date >= first_day_month)
                rec.decaissements_mois = sum(dec_mois.mapped('debit'))

            _logger.info(f"Total décaissements: {rec.total_decaissements}")

            # ═══════════════════════════════════════════════════════════════════
            # 3. TRESORERIE NETTE
            # ═══════════════════════════════════════════════════════════════════
            rec.tresorerie_nette = rec.total_encaissements - rec.total_decaissements

            # ═══════════════════════════════════════════════════════════════════
            # 4. CREANCES CLIENTS
            # ═══════════════════════════════════════════════════════════════════
            factures_ouvertes = self.env['account.move'].sudo().search([
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
            ])
            rec.total_creances = sum(factures_ouvertes.mapped('amount_residual'))

            factures_retard = factures_ouvertes.filtered(
                lambda i: i.invoice_date_due
                and i.invoice_date_due < today
                and i.amount_residual > 0
            )
            rec.creances_retard = sum(factures_retard.mapped('amount_residual'))

            # ═══════════════════════════════════════════════════════════════════
            # 5. TAUX DE RECOUVREMENT
            # ═══════════════════════════════════════════════════════════════════
            factures_payees = self.env['account.move'].sudo().search([
                ('move_type', '=', 'out_invoice'),
                ('payment_state', '=', 'paid'),
            ])
            rec.nb_factures_payees = len(factures_payees)
            total_f = len(factures_ouvertes) + len(factures_payees)
            rec.taux_recouvrement = (
                round(rec.nb_factures_payees / total_f * 100, 1)
                if total_f > 0 else 100.0
            )

            # ═══════════════════════════════════════════════════════════════════
            # 6. TAUX DE RETARD
            # ═══════════════════════════════════════════════════════════════════
            rec.taux_retard = (
                round(rec.creances_retard / rec.total_creances * 100, 1)
                if rec.total_creances > 0 else 0.0
            )

            # ═══════════════════════════════════════════════════════════════════
            # 7. HTML - Top 5 clients
            # ═══════════════════════════════════════════════════════════════════
            clients = {}
            if total_encaissements_payments > 0:
                for enc in encaissements_payments:
                    if enc.partner_id and enc.partner_id.name:
                        clients[enc.partner_id.name] = clients.get(enc.partner_id.name, 0.0) + enc.amount
            else:
                for line in encaissements_lines:
                    if line.partner_id and line.partner_id.name:
                        clients[line.partner_id.name] = clients.get(line.partner_id.name, 0.0) + line.credit

            if clients:
                top5 = sorted(clients.items(), key=lambda x: x[1], reverse=True)[:5]
                max_montant = top5[0][1] if top5 else 1
                html = '<div style="padding:8px 0;">'
                colors = ['#2563b8', '#27ae60', '#f39c12', '#8e44ad', '#16a085']
                for idx, (nom, montant) in enumerate(top5):
                    pct = round(montant / max_montant * 100) if max_montant > 0 else 0
                    color = colors[idx % len(colors)]
                    medaille = {1: '🥇', 2: '🥈', 3: '🥉'}.get(idx+1, f'#{idx+1}')
                    html += f'''
                    <div style="padding:10px 18px; border-bottom:1px solid #f0f4f8;">
                        <div style="display:flex; justify-content:space-between; margin-bottom:5px;">
                            <span style="font-weight:600;">{medaille} {nom}</span>
                            <span style="font-weight:700; color:{color};">{montant:,.2f} €</span>
                        </div>
                        <div style="background:#f0f4f8; border-radius:4px; height:6px;">
                            <div style="background:{color}; width:{pct}%; height:100%; border-radius:4px;"></div>
                        </div>
                    </div>'''
                html += '</div>'
                rec.top_clients_html = html
            else:
                rec.top_clients_html = '<div style="padding:20px; text-align:center;">📭 Aucun encaissement</div>'

            # ═══════════════════════════════════════════════════════════════════
            # 8. HTML - Encaissements mensuels
            # ═══════════════════════════════════════════════════════════════════
            mois_data = []
            max_montant = 0
            for i in range(11, -1, -1):
                mois = today.replace(day=1)
                m = mois.month - i
                y = mois.year
                while m <= 0:
                    m += 12
                    y -= 1
                mois = mois.replace(year=y, month=m, day=1)

                if mois.month == 12:
                    mois_suivant = mois.replace(year=mois.year + 1, month=1, day=1)
                else:
                    mois_suivant = mois.replace(month=mois.month + 1, day=1)

                montant = 0
                if total_encaissements_payments > 0:
                    enc_mois = encaissements_payments.filtered(
                        lambda p: p.date and p.date >= mois and p.date < mois_suivant
                    )
                    montant = sum(enc_mois.mapped('amount'))
                else:
                    enc_mois = encaissements_lines.filtered(
                        lambda l: l.date and l.date >= mois and l.date < mois_suivant
                    )
                    montant = sum(enc_mois.mapped('credit'))
                
                mois_data.append((mois.strftime('%b %Y'), montant))
                max_montant = max(max_montant, montant)

            html = '<div style="padding:8px 0;">'
            for libelle, montant in mois_data:
                pct = round(montant / max_montant * 100) if max_montant > 0 else 0
                color = '#27ae60' if pct >= 75 else '#2563b8' if pct >= 40 else '#bdc3c7'
                html += f'''
                <div style="padding:7px 18px; border-bottom:1px solid #f0f4f8; display:flex; align-items:center; gap:12px;">
                    <span style="min-width:68px;">{libelle}</span>
                    <div style="flex:1; background:#f0f4f8; border-radius:4px; height:8px;">
                        <div style="background:{color}; width:{pct}%; height:100%; border-radius:4px;"></div>
                    </div>
                    <span style="min-width:90px; text-align:right;">{montant:,.2f} €</span>
                </div>'''
            html += '</div>'
            rec.encaissements_mensuels_html = html

            # ═══════════════════════════════════════════════════════════════════
            # 9. HTML - Alertes
            # ═══════════════════════════════════════════════════════════════════
            if not factures_retard:
                rec.alertes_html = '<div style="padding:16px; text-align:center;">✅ Aucune facture en retard</div>'
            else:
                factures_triees = sorted(
                    factures_retard,
                    key=lambda f: (today - f.invoice_date_due).days,
                    reverse=True
                )[:10]
                html = '<div style="padding:8px 0;">'
                for facture in factures_triees:
                    jours = (today - facture.invoice_date_due).days
                    badge_color = '#c0392b' if jours > 90 else '#e67e22' if jours > 30 else '#f39c12'
                    html += f'''
                    <div style="padding:10px 18px; border-bottom:1px solid #fde8e8; display:flex; align-items:center; gap:12px;">
                        <span style="background:{badge_color}; color:white; padding:3px 8px; border-radius:12px; font-size:11px;">{jours}j</span>
                        <div style="flex:1;">
                            <div style="font-weight:600;">{facture.partner_id.name or 'Inconnu'}</div>
                            <div style="font-size:11px;">Facture {facture.name or '—'}</div>
                        </div>
                        <span style="font-weight:700; color:#c0392b;">{facture.amount_residual:,.2f} €</span>
                    </div>'''
                html += '</div>'
                rec.alertes_html = html

    # ──────────────────────────────────────────────────────────────────────────
    # Actions
    # ──────────────────────────────────────────────────────────────────────────

    def action_refresh(self):
        """Rafraîchir le dashboard."""
        self._compute_all()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_test_dashboard(self):
        """Action de test pour vérifier les données"""
        encaissements_payments = self.env['account.payment'].sudo().search([
            ('partner_type', '=', 'customer'),
            ('state', '=', 'posted'),
        ])
        total_payments = sum(encaissements_payments.mapped('amount'))
        
        encaissements_lines = self.env['account.move.line'].sudo().search([
            ('account_id.account_type', '=', 'asset_receivable'),
            ('credit', '>', 0),
            ('parent_state', '=', 'posted'),
        ])
        total_lines = sum(encaissements_lines.mapped('credit'))
        
        message = f"""
📊 RÉSULTAT DE LA RECHERCHE:

✅ Paiements (account.payment):
   • Nombre: {len(encaissements_payments)}
   • Montant: {total_payments:,.2f} €

✅ Écritures comptables (account.move.line):
   • Nombre: {len(encaissements_lines)}
   • Montant: {total_lines:,.2f} €
"""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '🔍 Diagnostic',
                'message': message,
                'type': 'info',
                'sticky': True,
            }
        }

    def action_view_encaissements(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Paiements Clients',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('partner_type', '=', 'customer')],
        }

    def action_view_decaissements(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Décaissements Fournisseurs',
            'res_model': 'account.payment',
            'view_mode': 'list,form',
            'domain': [('partner_type', '=', 'supplier')],
        }