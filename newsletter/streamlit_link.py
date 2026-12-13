"""Optional: a link to Good Morning, New York! in the CitySignal sidebar.

The newsletter is a separate web page (served by `python -m newsletter.server`), so CitySignal's Streamlit app is not
changed unless you add this one call. In action_agent/approval_ui.py, inside render_app(), after
`st.sidebar.divider()`, add:

    from newsletter.streamlit_link import render_sidebar_link
    render_sidebar_link(st)

Set NEWSLETTER_URL if the newsletter server runs somewhere other than http://127.0.0.1:8765/.
"""
from __future__ import annotations

import os

DEFAULT_URL = 'http://127.0.0.1:8765/'


def render_sidebar_link(st, url=None):
    url = url or os.environ.get('NEWSLETTER_URL', DEFAULT_URL)
    st.sidebar.link_button('☀️ Good Morning, New York!', url, use_container_width=True)
    st.sidebar.caption('Daily newsletter, games and Theme Studio (opens the newsletter server).')
