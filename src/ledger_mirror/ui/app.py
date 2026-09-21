"""The Streamlit app. ``ledger-mirror ui`` runs it as
``python -m streamlit run app.py -- --backup … --data-dir …``; the arguments
after ``--`` are read here with argparse. The data is loaded once per
process (``st.cache_resource``), so switching pages never recomputes."""

from __future__ import annotations

import argparse
import sys

import streamlit as st

# Absolute imports: `streamlit run` executes this file as a script, not as part of the package.
from ledger_mirror.ui import components, pages
from ledger_mirror.ui.data import load_demo
from ledger_mirror.ui.theme import CSS


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ledger-mirror ui")
    parser.add_argument("--backup", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--notes", default=None)
    parser.add_argument("--exclude", default=None)
    parser.add_argument("--fields", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--offline", action="store_true")
    return parser.parse_args(argv)


@st.cache_resource(show_spinner="Reading the ledger…")
def load(backup: str, data_dir: str, notes: str | None, exclude: str | None, fields: str | None, offline: bool):
    return load_demo(backup, data_dir, notes=notes, exclude=exclude, fields=fields, offline=offline)


def main() -> None:
    args = parse_args(sys.argv[1:])
    st.set_page_config(page_title="Zhenn's Ledger Mirror", page_icon="🪞", layout="wide", initial_sidebar_state="expanded")
    st.html(f"<style>{CSS}</style>")
    data = load(args.backup, args.data_dir, args.notes, args.exclude, args.fields, args.offline)

    def checkup() -> None:
        pages.page_checkup(data)

    def mirror() -> None:
        pages.page_mirror(data)

    def look() -> None:
        pages.page_look(data, args.model)

    entries = [
        ("checkup", st.Page(checkup, title="Check-up", icon=":material/stethoscope:", default=True)),  # the default page lives at /
        ("mirror", st.Page(mirror, title="Mirror", icon=":material/flip:", url_path="mirror")),
        ("look", st.Page(look, title="Look before you leap", icon=":material/visibility:", url_path="look")),
    ]
    navigation = st.navigation([page for _, page in entries], position="hidden")
    with st.sidebar:
        st.html(components.sidebar_head())
        for slug, page in entries:
            # The current entry gets a key ending in _active, which theme.CSS colours like the ledger's own nav.
            active = "_active" if page.title == navigation.title else ""
            with st.container(key=f"nav_{slug}{active}"):
                st.page_link(page, label=page.title, icon=page.icon)
        st.html(components.sidebar_foot(len(data.table), int((data.table["source"] != "silent").sum())))
    navigation.run()


if __name__ == "__main__":
    main()
