"""
app / components.py
Composants visuels réutilisables : en-tête franchise, jauge stade, carte joueur, demi-terrain SVG.
"""

from __future__ import annotations

import streamlit as st
from app.theme import TEAM_COLORS, fmt_m


def render_team_header(team_abbr: str, saison: str, subtitle: str = "") -> None:
    full_name, _, _ = TEAM_COLORS.get(team_abbr, (team_abbr, "#FEC524", "#4B90CD"))
    st.markdown(
        f"""
        <div class="arena-header">
            <div style="display:flex;align-items:center;gap:14px;">
                <span class="monogram">{team_abbr}</span>
                <div>
                    <div class="arena-title" style="font-size:1.55rem;line-height:1.1;">{full_name}</div>
                    <div style="color:#94A3B8;font-size:0.9rem;">Saison {saison} {('— ' + subtitle) if subtitle else ''}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_cap_gauge(
    total_cap_hit: int,
    salary_cap: int,
    luxury_tax: int,
    first_apron: int | None,
    second_apron: int | None,
) -> None:
    """Jauge de stade horizontale avec seuils visibles."""
    max_scale = max(second_apron or luxury_tax, total_cap_hit) * 1.08
    pct_hit = min(100.0, max(0.0, (total_cap_hit / max_scale) * 100))
    pct_cap = (salary_cap / max_scale) * 100
    pct_tax = (luxury_tax / max_scale) * 100

    markers = [
        f'<div style="position:absolute;left:{pct_cap:.1f}%;top:-6px;bottom:-6px;width:2px;background:#38BDF8;" title="Cap"></div>',
        f'<div style="position:absolute;left:{pct_tax:.1f}%;top:-6px;bottom:-6px;width:2px;background:#F59E0B;" title="Tax"></div>',
    ]
    if first_apron:
        pct_a1 = (first_apron / max_scale) * 100
        markers.append(f'<div style="position:absolute;left:{pct_a1:.1f}%;top:-6px;bottom:-6px;width:2px;background:#F97316;" title="1er Apron"></div>')
    if second_apron:
        pct_a2 = (second_apron / max_scale) * 100
        markers.append(f'<div style="position:absolute;left:{pct_a2:.1f}%;top:-6px;bottom:-6px;width:2px;background:#EF4444;" title="2e Apron"></div>')

    st.markdown(
        f"""
        <div style="background:#131A26;padding:14px 18px;border-radius:10px;border:1px solid #222B3A;margin-bottom:14px;">
            <div style="display:flex;justify-content:space-between;font-size:0.85rem;color:#94A3B8;margin-bottom:8px;">
                <span>Masse salariale : <strong class="mono-val" style="color:#F1F5F9;">{fmt_m(total_cap_hit)}</strong></span>
                <span>Cap : <span class="mono-val" style="color:#38BDF8;">{fmt_m(salary_cap)}</span> | Tax : <span class="mono-val" style="color:#F59E0B;">{fmt_m(luxury_tax)}</span></span>
            </div>
            <div style="position:relative;height:16px;background:#1E293B;border-radius:8px;">
                <div style="width:{pct_hit:.1f}%;height:100%;background:linear-gradient(90deg,var(--accent),#22C55E);border-radius:8px;"></div>
                {''.join(markers)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_player_card(
    player_id: int,
    player_name: str,
    position: str | None,
    cap_hit: int | None,
    surplus: int | None = None,
    signal: str | None = None,
) -> None:
    initials = "".join(w[0] for w in player_name.split()[:2]).upper()
    photo_url = f"https://cdn.nba.com/headshots/nba/latest/260x190/{player_id}.png"

    badge_html = '<span class="badge-warn">n.d.</span>'
    if signal and "SOUS-PAYÉ" in signal:
        badge_html = '<span class="badge-ok">SOUS-PAYÉ</span>'
    elif signal and "SUR-PAYÉ" in signal:
        badge_html = '<span class="badge-bad">SUR-PAYÉ</span>'

    st.markdown(
        f"""
        <div class="player-card">
            <div style="display:flex;align-items:center;gap:10px;">
                <img src="{photo_url}" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';"
                     style="width:52px;height:38px;object-fit:cover;border-radius:6px;background:#1E293B;" />
                <div style="display:none;width:52px;height:38px;border-radius:6px;background:#1E293B;align-items:center;justify-content:center;font-weight:700;color:var(--accent);">{initials}</div>
                <div style="flex:1;">
                    <div style="font-weight:700;font-size:0.95rem;">{player_name}</div>
                    <div style="color:#94A3B8;font-size:0.8rem;">{position or 'Poste n.d.'}</div>
                </div>
                {badge_html}
            </div>
            <div style="display:flex;justify-content:space-between;margin-top:10px;font-size:0.82rem;">
                <span>Salaire : <strong class="mono-val">{fmt_m(cap_hit)}</strong></span>
                <span>Surplus : <strong class="mono-val">{fmt_m(surplus)}</strong></span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_half_court_svg(players: list[dict]) -> None:
    """Demi-terrain SVG plaçant les joueurs selon leur poste connu."""
    pos_coords = {
        "Guard": [(140, 210), (260, 210)],
        "Guard-Forward": [(85, 165)],
        "Forward-Guard": [(315, 165)],
        "Forward": [(90, 125), (310, 125)],
        "Forward-Center": [(155, 85)],
        "Center-Forward": [(245, 85)],
        "Center": [(200, 65)],
    }
    used = {k: 0 for k in pos_coords}
    dots = []
    for p in players:
        pos = p.get("position")
        if pos not in pos_coords:
            continue
        idx = used[pos]
        coords_list = pos_coords[pos]
        x, y = coords_list[idx % len(coords_list)]
        if idx >= len(coords_list):
            x += (idx * 12) % 30 - 15
        used[pos] += 1
        label = p["player_name"].split()[-1][:10]
        dots.append(
            f'<circle cx="{x}" cy="{y}" r="12" fill="var(--accent)" stroke="#0B0F17" stroke-width="2" />'
            f'<text x="{x}" y="{y+24}" text-anchor="middle" fill="#F1F5F9" font-size="10" font-family="Inter">{label}</text>'
        )

    svg = f"""
    <svg viewBox="0 0 400 260" style="width:100%;max-width:440px;background:#131A26;border:1px solid #222B3A;border-radius:10px;">
        <rect x="10" y="10" width="380" height="240" fill="none" stroke="#334155" stroke-width="2"/>
        <rect x="130" y="10" width="140" height="110" fill="none" stroke="#334155" stroke-width="2"/>
        <circle cx="200" cy="120" r="40" fill="none" stroke="#334155" stroke-width="2"/>
        <path d="M 45 10 L 45 80 A 155 155 0 0 0 355 80 L 355 10" fill="none" stroke="#334155" stroke-width="2"/>
        {''.join(dots)}
    </svg>
    """
    st.markdown(svg, unsafe_allow_html=True)
