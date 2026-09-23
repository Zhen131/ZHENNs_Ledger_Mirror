"""The Streamlit app. ``ledger-mirror ui`` runs it as
``python -m streamlit run app.py -- --backup … --data-dir … --lang …``; the
arguments after ``--`` are read here with argparse. The data is loaded once
per process (``st.cache_resource``), so switching pages or languages never
recomputes.

The interface language: the URL's ``?lang=`` when it names a listed language,
otherwise ``--lang``. The switch at the bottom of the sidebar writes the chosen
code into that query parameter (``on_change``), so the choice survives a page
change, a refresh and a copied URL — and is written to no file. (Streamlit's
own ``bind="query-params"`` was not used: it puts the option's *label* in the
URL, ``?lang=中文``, where the ledger's language codes belong.)"""

from __future__ import annotations

import argparse
import sys

import streamlit as st

# Absolute imports: `streamlit run` executes this file as a script, not as part of the package.
from ledger_mirror.i18n import DEFAULT_LANGUAGE, LANGUAGES, NATIVE_NAMES, is_language, translator
from ledger_mirror.ui import components, pages
from ledger_mirror.ui.data import is_simulated, load_demo
from ledger_mirror.ui.theme import CSS

LANG_PARAM = "lang"  # the query parameter
SWITCH_KEY = "language"  # the switch widget's key (session state); its container is keyed lang_switch for theme.CSS


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ledger-mirror ui")
    parser.add_argument("--backup", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--notes", default=None)
    parser.add_argument("--exclude", default=None)
    parser.add_argument("--fields", default=None)
    parser.add_argument("--journal", default=None)
    parser.add_argument("--journal-fields", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--lang", choices=LANGUAGES, default=DEFAULT_LANGUAGE)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--simulated", action="store_true")
    return parser.parse_args(argv)


def current_language(default: str) -> str:
    """The URL's ``?lang=`` when it names a listed language, else ``default`` (the ``--lang`` the app started with)."""
    chosen = st.query_params.get(LANG_PARAM)
    return chosen if is_language(chosen) else default


def remember_language(default: str) -> None:
    """The switch's ``on_change``: put the chosen code in the URL (drop the parameter when it is the start-up default).
    Callbacks run before the script, so the page that follows already reads the new language."""
    chosen = st.session_state.get(SWITCH_KEY)
    if not is_language(chosen) or chosen == default:
        st.query_params.pop(LANG_PARAM, None)
    else:
        st.query_params[LANG_PARAM] = chosen


@st.cache_resource(show_spinner=False)
def load(backup: str, data_dir: str, notes: str | None, exclude: str | None, fields: str | None, offline: bool,
         journal: str | None = None, journal_fields: str | None = None):
    return load_demo(backup, data_dir, notes=notes, exclude=exclude, fields=fields, offline=offline, journal=journal, journal_fields=journal_fields)


def main() -> None:
    args = parse_args(sys.argv[1:])
    lang = current_language(args.lang)
    t = translator(lang)
    st.set_page_config(page_title=t("app.title"), page_icon="🪞", layout="wide", initial_sidebar_state="expanded")
    st.html(f"<style>{CSS}</style>")
    with st.spinner(t("app.loading")):
        data = load(args.backup, args.data_dir, args.notes, args.exclude, args.fields, args.offline, args.journal, args.journal_fields)

    def checkup() -> None:
        pages.page_checkup(data, lang)

    def mirror() -> None:
        pages.page_mirror(data, lang)

    def look() -> None:
        pages.page_look(data, args.model, lang, backup=args.backup)

    entries = [
        ("checkup", st.Page(checkup, title=t("nav.checkup"), icon=":material/stethoscope:", default=True)),  # the default page lives at /
        ("mirror", st.Page(mirror, title=t("nav.mirror"), icon=":material/flip:", url_path="mirror")),
        ("look", st.Page(look, title=t("nav.look"), icon=":material/visibility:", url_path="look")),
    ]
    navigation = st.navigation([page for _, page in entries], position="hidden")
    # a page link drops the query string unless told to carry it; the default language needs no parameter
    carry = {LANG_PARAM: lang} if lang != args.lang else None
    with st.sidebar:
        st.html(components.sidebar_head(lang))
        for slug, page in entries:
            # The current entry gets a key ending in _active, which theme.CSS colours like the ledger's own nav.
            active = "_active" if page.title == navigation.title else ""
            with st.container(key=f"nav_{slug}{active}"):
                st.page_link(page, label=page.title, icon=page.icon, query_params=carry)
        with st.container(key="lang_switch"):
            # each language is named in its own words (NATIVE_NAMES), whatever the interface language
            st.segmented_control(
                t("sidebar.language"),
                LANGUAGES,
                format_func=NATIVE_NAMES.get,
                key=SWITCH_KEY,
                default=lang,
                required=True,
                on_change=remember_language,
                args=(args.lang,),
                label_visibility="collapsed",
                width="stretch",
            )
        st.html(components.sidebar_foot(len(data.table), int((data.table["source"] != "silent").sum()), lang))
    if is_simulated(args.backup, args.simulated):  # on top of whichever page runs next
        st.html(components.simulated_banner(lang))
    navigation.run()


if __name__ == "__main__":
    main()
