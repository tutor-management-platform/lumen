from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

LAYOUTS = Path(__file__).parent / "templates"


class EmailRenderer:
    def __init__(self, templates: Path) -> None:
        self._environment = Environment(
            loader=FileSystemLoader([templates, LAYOUTS]),
            autoescape=select_autoescape(enabled_extensions=("html",), default_for_string=False),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def render(self, template: str, /, **context: object) -> tuple[str, str]:
        text = self._environment.get_template(f"{template}.txt").render(context)
        html = self._environment.get_template(f"{template}.html").render(context)
        return text, html
