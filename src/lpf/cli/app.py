"""Unified ``lpf`` CLI: extra detection + Typer root (T035).

``main()`` stays usable without Typer so ``lpf scrape status`` on an
analytics-only install exits 4 with an actionable message (FR-006).
The Typer application is built lazily when a real command (or ``--help``)
needs it.

``from __future__ import annotations`` is intentionally omitted: Typer
evaluates parameter annotations at command-registration time and needs
real ``typer.Option`` objects, not postponed strings.
"""

import importlib.util
import sys
from pathlib import Path
from typing import Annotated, Any

_EXTRA_PROBES: dict[str, str] = {
    "scraping": "playwright",
    "analytics": "pandas",
}

_MISSING_EXTRA_TEMPLATE = (
    "This command requires the '{extra}' extra.\n"
    'Install it with: pip install "lpf[{extra}]"\n'
)  # T044 / FR-006: name the extra and the install command; never a raw ImportError.

_VALUE_OPTIONS = frozenset({"--data-dir"})
_HELP_FLAGS = frozenset({"-h", "--help"})
_VERSION_FLAGS = frozenset({"--version"})

_typer_app: Any = None


def _positional_tokens(argv: list[str]) -> list[str]:
    """Return positional argv tokens, skipping flags and their values."""
    tokens: list[str] = []
    skip_next = False
    for arg in argv:
        if skip_next:
            skip_next = False
            continue
        if not arg or arg.startswith("-"):
            name = arg.split("=", 1)[0] if arg else ""
            if name in _VALUE_OPTIONS and "=" not in arg:
                skip_next = True
            continue
        tokens.append(arg)
    return tokens


def required_extra(argv: list[str]) -> str | None:
    """Return the extra required by the first positional group, if any."""
    tokens = _positional_tokens(argv)
    if not tokens:
        return None
    group = tokens[0]
    if group == "scrape":
        return "scraping"
    if group == "analyze":
        return "analytics"
    return None


def extra_is_installed(extra: str) -> bool:
    """Return True when the probe module for *extra* can be imported."""
    probe = _EXTRA_PROBES.get(extra)
    if probe is None:
        return True
    return importlib.util.find_spec(probe) is not None


def missing_extra_message(extra: str) -> str:
    return _MISSING_EXTRA_TEMPLATE.format(extra=extra)


_SOURCE_TYPE_NAMES = frozenset(
    {
        "ConnectionError",
        "TimeoutError",
        "DiscoveryBrowserError",
        "MatcheventCaptureError",
        "MatcheventNotFoundError",
        "SupportCaptureError",
        "SquadsCaptureError",
        "CrestsCaptureError",
        "BirthdaysCaptureError",
    }
)
_SCOPE_FRAGMENTS = (
    "partido is required",
    "partidos must",
    "requires either torneo or partido",
    "analyze_pass_heatmap requires",
    "unsupported",
    "invalid combination",
    "scope",
    "muestra insuficiente",
    "arquero",
    "player-radar",
)


def exit_code_for(exc: BaseException) -> int:
    """Map a domain exception to the CLI contract exit code.

    * ``1`` — data or configuration (missing root, unknown team/tournament, no data)
    * ``2`` — usage or scope (required selector, invalid combination)
    * ``3`` — source failure during scrape (browser, network)
    * ``4`` — missing extra (handled in ``main``; not assigned here)
    """
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return 3
    if type(exc).__name__ in _SOURCE_TYPE_NAMES:
        return 3
    if isinstance(exc, ValueError):
        text = str(exc).lower()
        if any(fragment in text for fragment in _SCOPE_FRAGMENTS):
            return 2
        if "required" in text or "must be" in text:
            return 2
        return 1
    if isinstance(exc, (FileNotFoundError, NotADirectoryError, RuntimeError, OSError)):
        return 1
    return 1


def _wants_help(argv: list[str]) -> bool:
    if any(arg in _HELP_FLAGS for arg in argv):
        return True
    tokens = _positional_tokens(argv)
    return len(tokens) == 1 and tokens[0] in {"scrape", "analyze"}


def _wants_version(argv: list[str]) -> bool:
    return any(arg in _VERSION_FLAGS for arg in argv)


def _emit_stdlib_help() -> None:
    sys.stdout.write(
        "Usage: lpf [OPTIONS] COMMAND [ARGS]...\n\n"
        "Liga Profesional Argentina — scraping and analytics.\n\n"
        "Options:\n"
        "  --data-dir PATH         Explicit data-root path\n"
        "  --json                  Emit JSON on stdout\n"
        "  -v, --verbose           Increase log detail\n"
        "  --quiet                 Warnings and errors only\n"
        "  --version               Show the package version\n"
        "  --help                  Show this message and exit\n\n"
        "Commands:\n"
        "  scrape   Discover, capture and report event coverage\n"
        "  analyze  Plot shots, passes, networks, heatmaps, radar; fit xG\n"
    )


def _emit_stdlib_version() -> None:
    from lpf import __version__

    sys.stdout.write(f"{__version__}\n")


def _build_typer_app() -> Any:
    """Build the Typer app with global options and both command groups."""
    import typer

    from lpf import __version__

    app = typer.Typer(
        name="lpf",
        help="Liga Profesional Argentina — scraping and analytics.",
        no_args_is_help=True,
        pretty_exceptions_enable=False,
        pretty_exceptions_show_locals=False,
    )
    scrape_app = typer.Typer(
        name="scrape",
        help="Discover, capture and report event coverage.",
        no_args_is_help=True,
    )
    analyze_app = typer.Typer(
        name="analyze",
        help="Plot shots, passes, networks, heatmaps, radar; fit xG.",
        no_args_is_help=True,
    )
    app.add_typer(scrape_app, name="scrape")
    app.add_typer(analyze_app, name="analyze")

    def _version_callback(value: bool) -> None:
        if value:
            typer.echo(__version__)
            raise typer.Exit(0)

    @app.callback()
    def _root(
        ctx: typer.Context,
        data_dir: Annotated[
            Path | None,
            typer.Option("--data-dir", help="Explicit data-root path"),
        ] = None,
        json_output: Annotated[
            bool,
            typer.Option("--json", help="Emit JSON on stdout"),
        ] = False,
        verbose: Annotated[
            int,
            typer.Option("-v", "--verbose", count=True, help="Increase log detail"),
        ] = 0,
        quiet: Annotated[
            bool,
            typer.Option("--quiet", help="Warnings and errors only"),
        ] = False,
        version: Annotated[
            bool,
            typer.Option(
                "--version",
                help="Show the package version",
                callback=_version_callback,
                is_eager=True,
            ),
        ] = False,
    ) -> None:
        ctx.ensure_object(dict)
        ctx.obj["data_dir"] = data_dir
        ctx.obj["json"] = json_output
        ctx.obj["verbose"] = verbose
        ctx.obj["quiet"] = quiet
        if data_dir is not None:
            from lpf.core.config import configure

            configure(data_dir)

    from lpf.cli.analytics import register_analyze_commands
    from lpf.cli.scraping import register_scrape_commands

    register_scrape_commands(scrape_app)
    register_analyze_commands(analyze_app)

    return app


def get_app() -> Any:
    """Return the cached Typer application, building it on first use."""
    global _typer_app
    if _typer_app is None:
        _typer_app = _build_typer_app()
    return _typer_app


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    extra = required_extra(args)
    if extra and not _wants_help(args):
        try:
            installed = extra_is_installed(extra)
        except ImportError:
            installed = False
        if not installed:
            sys.stderr.write(missing_extra_message(extra))
            raise SystemExit(4)

    try:
        app = get_app()
    except ImportError:
        if _wants_version(args):
            _emit_stdlib_version()
            raise SystemExit(0)
        if _wants_help(args) or not args:
            _emit_stdlib_help()
            raise SystemExit(0)
        sys.stderr.write(missing_extra_message("cli"))
        raise SystemExit(4)

    try:
        app(args=args, prog_name="lpf")
    except SystemExit:
        raise
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        raise SystemExit(exit_code_for(exc)) from exc
