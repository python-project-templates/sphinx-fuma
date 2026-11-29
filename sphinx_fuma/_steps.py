"""The ``fuma-steps`` directive.

The stylesheet draws a rail of circled step numbers from the headings inside
the container.
"""

from docutils import nodes
from docutils.parsers.rst import Directive
from sphinx.util.docutils import is_directive_registered

__all__ = ("setup_steps",)


class StepsDirective(Directive):
    """Wrap nested content so each child heading renders as a numbered step."""

    has_content = True
    optional_arguments = 0
    final_argument_whitespace = False

    def run(self):
        container = nodes.container(classes=["fd-steps"])
        self.state.nested_parse(self.content, self.content_offset, container)
        return [container]


def _register_steps_alias(app) -> None:
    if not is_directive_registered("steps"):
        app.add_directive("steps", StepsDirective)


def setup_steps(app) -> None:
    app.add_directive("fuma-steps", StepsDirective)
    # Wait for all extensions and the HTML theme to register their directives.
    app.connect("builder-inited", _register_steps_alias)
