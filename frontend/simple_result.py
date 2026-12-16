"""Compact presentation for all investigation input modes."""
from html import escape
import streamlit as st
from frontend.risk_summary import summarize


def show_summary(report):
    result = summarize(report)
    amount = result.score
    value = '—' if amount is None else str(amount)
    color = result.color
    length = 2 * 3.141592653589793 * 52
    fill = length * (amount or 0) / 100
    st.html(f'''<section style="display:flex;gap:24px;align-items:center;flex-wrap:wrap;padding:22px;border:1px solid #a6aca5;border-radius:16px;margin:12px 0">
      <svg viewBox="0 0 144 144" width="144" height="144" role="img" aria-label="Observed risk index {escape(value)} out of 100">
      <circle cx="72" cy="72" r="52" fill="none" stroke="#c6cbc6" stroke-width="11" opacity="0.6"/>
      <circle cx="72" cy="72" r="52" fill="none" stroke="{color}" stroke-width="11" stroke-linecap="round" stroke-dasharray="{fill:.2f} {length:.2f}" transform="rotate(-90 72 72)"/>
      <text x="72" y="72" fill="{color}" text-anchor="middle" dominant-baseline="middle" font-size="32" font-weight="700">{escape(value)}</text>
      <text x="72" y="94" fill="currentColor" font-size="12" text-anchor="middle">risk index /100</text></svg>
      <div style="flex:1;min-width:220px"><div style="font-size:24px;font-weight:700;color:{color}">{escape(result.headline)}</div>
      <p style="margin:8px 0">{escape(result.note)}</p><p style="margin:8px 0"><strong>Public evidence:</strong> {escape(result.evidence)}</p></div></section>''')
    st.caption('Evidence severity index: 0 = no concrete warning, 50 = suspicious, 100 = serious warning. Not a probability that the job is fake. A dash means insufficient analysis.')
    indicators = report.get('content', {}).get('indicators', [])
    confirmed = [i for i in indicators if i.get('certainty') == 'confirmed_in_text']
    if confirmed:
        st.markdown('**Why this result?**')
        for item in confirmed[:3]:
            st.text(str(item.get('explanation') or item.get('category', 'Warning')))
    source = report.get("source", {})
    supplementary = source.get("supplementary_evidence", {})
    if matches := supplementary.get("sources", []):
        st.markdown("**Matching public pages**")
        st.caption("These pages repeat details from the advertisement; they may be copies and are not proof of authenticity.")
        for item in matches:
            st.text(item.get("title") or item.get("domain", "Public page"))
            st.text(item.get("url", ""))
        with st.expander("Supplementary search details"):
            st.json(supplementary)
    elif supplementary:
        with st.expander("Supplementary search details"):
            st.json(supplementary)
    model = report.get("content", {}).get("model", "")
    if model:
        st.caption("Content analysis: " + str(model))
    st.caption(f"Investigation completed in {report.get('seconds', 0):.1f} seconds")
