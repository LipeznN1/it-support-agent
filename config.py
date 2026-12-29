"""Loads the settings and resolves paths relative to the agent folder."""
import configparser
import os

BASE = os.path.dirname(os.path.abspath(__file__))

CFG = configparser.ConfigParser(interpolation=None)
# config.ini overrides the defaults of config.example.ini.
# utf-8-sig accepts files saved by Notepad with or without BOM.
CFG.read([os.path.join(BASE, "config.example.ini"), os.path.join(BASE, "config.ini")],
         encoding="utf-8-sig")


def resolve_path(p: str) -> str:
    """Absolute path; relative ones start at the agent folder."""
    p = os.path.expandvars(p.strip().strip('"'))
    return p if os.path.isabs(p) else os.path.join(BASE, p)
