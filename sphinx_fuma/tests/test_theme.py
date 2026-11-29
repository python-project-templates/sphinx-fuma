import re
import subprocess
import sys
from pathlib import Path

import pytest
from sphinx.application import Sphinx

from sphinx_fuma._options import build_context

CONF_PY = """
extensions = ["myst_parser", "sphinx_fuma"]
myst_enable_extensions = []
project = "Demo"
html_theme = "fuma"
html_theme_options = {
    "github_url": "https://github.com/example/demo",
    "nav_links": [
        {"title": "Blog", "url": "https://example.com/blog"},
        {"title": "PyPI", "url": "https://pypi.org/project/demo/"},
        {"title": "Conda", "url": "https://anaconda.org/conda-forge/demo"},
        {"title": "Docs", "url": "https://docs.example.com"},
        {"title": "Artifactory", "url": "https://example.jfrog.io/ui/repos/tree/General"},
        {"title": "LLMs", "url": "llms.txt"},
        {"title": "Home", "url": "index.html"},
        {"title": "Source", "url": "https://github.com/example/source"},
    ],
    "light_css_variables": {"color-fd-primary": "red"},
    "sidebar_tabs": [
        {"title": "Guides", "url": "guide.html", "description": "How to", "icon": "rocket", "match": "guide"},
        {"title": "Reference", "url": "index.html", "description": "Details", "icon": "book", "match": "index"},
    ],
}
"""

INDEX_MD = """
# Demo

Intro text.

```{toctree}
:caption: Guides

guide
```
"""

GUIDE_MD = """---
icon: rocket
---

# Guide

## First section

Content about widgets.

### Nested heading

More detail.

## Second section

Other content.

```{steps}
### Install it

Pull it down from the index.

### Run it

Start the server.
```

```{files}
- src/
  - app.py
- pyproject.toml
```
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    src = tmp_path_factory.mktemp("src")
    (src / "conf.py").write_text(CONF_PY)
    (src / "index.md").write_text(INDEX_MD)
    (src / "guide.md").write_text(GUIDE_MD)
    out = src / "_build"
    Sphinx(str(src), str(src), str(out), str(out / ".doctrees"), "html", freshenv=True, status=None).build()
    return out


@pytest.fixture(scope="module")
def built_system_fonts(tmp_path_factory) -> Path:
    src = tmp_path_factory.mktemp("src_system_fonts")
    (src / "conf.py").write_text(
        'extensions = ["myst_parser", "sphinx_fuma"]\nproject = "Demo"\nhtml_theme = "fuma"\nhtml_theme_options = {"fonts": "system"}\n'
    )
    (src / "index.md").write_text("# Demo\n\nText.\n")
    out = src / "_build"
    Sphinx(str(src), str(src), str(out), str(out / ".doctrees"), "html", freshenv=True, status=None).build()
    return out


class TestBuildContext:
    def test_defaults(self):
        context = build_context({})
        assert context["fuma_layout"] == "docs"
        assert context["fuma_toc_style"] == "normal"
        assert context["fuma_hide_toc"] is False
        assert context["fuma_search"] is True
        assert context["fuma_nav_links"] == []
        assert context["fuma_default_open_level"] == 0

    def test_invalid_choices_fall_back(self):
        context = build_context({"theme_layout": "spaceship", "theme_toc_style": "fancy"})
        assert context["fuma_layout"] == "docs"
        assert context["fuma_toc_style"] == "normal"

    def test_flags_accept_theme_conf_strings(self):
        assert build_context({"theme_search": "false"})["fuma_search"] is False
        assert build_context({"theme_sidebar_hide_name": "true"})["fuma_sidebar_hide_name"] is True

    @pytest.mark.parametrize("value", [True, "true", "yes", "on", "1", "", None])
    def test_hide_toc_metadata(self, value):
        assert build_context({"meta": {"hide-toc": value}})["fuma_hide_toc"] is True

    @pytest.mark.parametrize("value", [False, "false", "no", "off", "0"])
    def test_hide_toc_can_be_disabled(self, value):
        assert build_context({"meta": {"hide-toc": value}})["fuma_hide_toc"] is False

    def test_nav_links_from_string(self):
        links = build_context({"theme_nav_links": "Blog|https://example.com, Docs|/docs"})["fuma_nav_links"]
        assert links == [
            {"title": "Blog", "url": "https://example.com", "external": True},
            {"title": "Docs", "url": "/docs", "external": False, "icon": "book"},
        ]

    def test_nav_links_from_mappings(self):
        links = build_context({"theme_nav_links": [{"name": "API", "href": "/api"}]})["fuma_nav_links"]
        assert links == [{"title": "API", "url": "/api", "external": False}]

    @pytest.mark.parametrize(
        ("title", "url", "icon"),
        [
            ("Package", "https://pypi.org/project/demo/", "python"),
            ("Package", "https://PYPI.ORG/project/demo/?version=1#files", "python"),
            ("Package", "https://pypi.python.org/pypi/demo", "python"),
            ("Package", "//pypi.org/project/demo/", "python"),
            ("Channel", "https://anaconda.org/conda-forge/demo", "conda"),
            ("Channel", "https://conda.anaconda.org/conda-forge", "conda"),
            ("Channel", "https://repo.anaconda.com/pkgs/main", "conda"),
            ("Channel", "https://anaconda.com", "conda"),
            ("Packages", "https://example.jfrog.io/ui/repos/tree/General", "artifactory"),
            ("Packages", "https://artifactory.example.com", "artifactory"),
            ("Packages", "https://packages.example.com/artifactory/python-local/", "artifactory"),
            ("aRtIfAcToRy", "https://packages.example.com", "artifactory"),
            ("Guide", "https://demo.readthedocs.io/en/latest/", "book"),
            ("Guide", "https://demo.readthedocs.org/en/latest/", "book"),
            ("Guide", "https://docs.example.com", "book"),
            ("Guide", "/docs/index.html", "book"),
            ("Guide", "documentation.html", "book"),
            ("DoCuMeNtAtIoN", "https://example.com/guide", "book"),
            ("AI", "llms.txt", "sparkles"),
            ("AI", "../llms-full.txt?download=1#top", "sparkles"),
            ("AI", "https://example.com/project/llms.txt", "sparkles"),
            ("Source", "https://github.com/example/demo", "github"),
            ("Home", "https://example.com", "house"),
            ("PyPI", "https://packages.example.com/simple", "python"),
            ("Conda", "https://packages.example.com/channel", "conda"),
            ("Blog", "https://example.com/blog", ""),
            ("Package", "https://pypi.org.example.com/project/demo/", ""),
            ("Guide", "https://example.com/?next=https://docs.example.com", ""),
            ("Package", "https://example.com/path/anaconda.org/demo", ""),
            ("Guide", "https://notdocs.example.com", ""),
            ("Docs", "mailto:docs@example.com", ""),
            ("Broken", "https://[broken", ""),
        ],
    )
    def test_standard_link_icons(self, title, url, icon):
        links = build_context({"theme_nav_links": [{"title": title, "url": url}]})["fuma_nav_links"]
        assert isinstance(links, list)
        link = links[0]
        assert link.get("icon", "") == icon
        assert link["title"] == title
        assert link["url"] == url

    def test_link_icons_apply_to_pairs(self):
        links = build_context({"theme_nav_links": [("Package", "https://pypi.org/project/demo/")]})["fuma_nav_links"]
        assert isinstance(links, list)
        link = links[0]
        assert link["icon"] == "python"

    def test_css_overrides_render_both_modes(self):
        css = build_context(
            {
                "theme_light_css_variables": {"color-fd-primary": "red"},
                "theme_dark_css_variables": {"--color-fd-primary": "blue"},
            }
        )["fuma_css_overrides"]
        assert isinstance(css, str)
        assert ":root {\n  --color-fd-primary: red;\n}\n" in css
        assert "html.dark {\n  --color-fd-primary: blue;\n}\n" in css

    def test_dark_overrides_also_cover_system_preference(self):
        css = build_context({"theme_dark_css_variables": {"color-fd-primary": "blue"}})["fuma_css_overrides"]
        assert isinstance(css, str)
        assert "@media (prefers-color-scheme: dark) {\nhtml:not(.light) {" in css

    def test_no_media_block_without_dark_overrides(self):
        css = build_context({"theme_light_css_variables": {"color-fd-primary": "red"}})["fuma_css_overrides"]
        assert isinstance(css, str)
        assert "prefers-color-scheme" not in css

    def test_edit_url_derived_from_github_url(self):
        context = build_context(
            {
                "theme_github_url": "https://github.com/example/demo",
                "pagename": "guide",
                "page_source_suffix": ".md",
            }
        )
        assert context["fuma_edit_url"] == "https://github.com/example/demo/edit/HEAD/guide.md"

    def test_no_edit_url_without_a_page(self):
        assert build_context({"theme_github_url": "https://example.com/x"})["fuma_edit_url"] == ""


class TestRenderedOutput:
    def test_llms_menu_is_absent_without_llms_output(self, built):
        assert 'class="fd-llms"' not in (built / "index.html").read_text()

    @pytest.mark.parametrize(
        ("region", "closing_tag", "links_container"),
        [("fd-subnav", "header", "fd-nav-links"), ("fd-sidebar", "aside", "fd-toolbar")],
    )
    @pytest.mark.parametrize(
        ("title", "url", "icon"),
        [
            ("PyPI", "https://pypi.org/project/demo/", "python"),
            ("Conda", "https://anaconda.org/conda-forge/demo", "conda"),
            ("Docs", "https://docs.example.com", "book"),
            ("Artifactory", "https://example.jfrog.io/ui/repos/tree/General", "artifactory"),
            ("LLMs", "llms.txt", "sparkles"),
            ("Home", "index.html", "house"),
            ("Source", "https://github.com/example/source", "github"),
        ],
    )
    def test_standard_links_render_accessible_icons(self, built, region, closing_tag, links_container, title, url, icon):
        html = (built / "guide.html").read_text()
        region_html = html.split(f'id="{region}"', 1)[1].split(f"</{closing_tag}>", 1)[0]
        region_html = region_html.split(f'class="{links_container}"', 1)[1]
        anchor = re.search(r'<a\b[^>]*href="' + re.escape(url) + r'"[^>]*>(.*?)</a>', region_html, re.DOTALL)
        assert anchor is not None
        assert f'aria-label="{title}"' in anchor.group(0)
        assert f'title="{title}"' in anchor.group(0)
        assert "<svg" in anchor.group(1)
        assert f"fd-icon-{icon}" in anchor.group(1)
        assert 'aria-hidden="true"' in anchor.group(1)
        assert re.sub(r"<[^>]+>", "", anchor.group(1)).strip() == ""
        assert ('target="_blank"' in anchor.group(0)) == url.startswith("https://")

    def test_unknown_navigation_link_retains_text(self, built):
        html = (built / "guide.html").read_text()
        assert html.count('href="https://example.com/blog" target="_blank" rel="noopener" title="Blog">Blog</a>') == 2

    def test_static_assets_are_copied(self, built):
        static = built / "_static"
        assert (static / "fuma.css").is_file()
        assert (static / "fuma-code.css").is_file()
        assert (static / "fuma.js").is_file()

    def test_bundled_fonts_are_shipped_and_linked(self, built):
        fonts = built / "_static" / "fonts"
        assert (fonts / "geist-latin-variable.woff2").is_file()
        assert (fonts / "jetbrains-mono-latin-variable.woff2").is_file()
        assert "fonts/fuma-fonts.css" in (built / "guide.html").read_text()

    def test_font_licences_travel_with_the_fonts(self, built):
        fonts = built / "_static" / "fonts"
        for name in ("Geist-LICENSE.txt", "JetBrainsMono-LICENSE.txt"):
            assert "SIL Open Font License" in (fonts / name).read_text()

    def test_layout_landmarks_are_present(self, built):
        html = (built / "guide.html").read_text()
        for landmark in ('id="fd-layout"', 'id="fd-subnav"', 'id="fd-sidebar"', 'id="fd-toc"', 'id="fd-main"'):
            assert landmark in html

    def test_navigation_lives_in_the_sidebar(self, built):
        html = (built / "guide.html").read_text()
        sidebar = html.split('id="fd-sidebar"', 1)[1].split("</aside>", 1)[0]
        assert "fd-brand" in sidebar
        assert "fd-search-trigger" in sidebar
        assert "fd-theme-switch" in sidebar

    def test_theme_switch_offers_both_modes(self, built):
        html = (built / "guide.html").read_text()
        assert 'data-fd-theme="light"' in html
        assert 'data-fd-theme="dark"' in html

    def test_page_icon_metadata_renders_in_the_sidebar(self, built):
        html = (built / "index.html").read_text()
        sidebar = html.split('id="fd-sidebar"', 1)[1].split("</aside>", 1)[0]
        assert "fd-link-icon" in sidebar

    def test_navigator_lists_tabs_and_marks_the_active_one(self, built):
        html = (built / "guide.html").read_text()
        assert "fd-navigator" in html
        assert "How to" in html and "Details" in html
        active = html.split('class="fd-navigator-option', 1)[1][:20]
        assert "fd-current" in active

    def test_toc_rail_is_an_svg_with_track_and_thumb(self, built):
        html = (built / "guide.html").read_text()
        assert 'class="fd-toc-rail"' in html
        assert 'class="fd-toc-track"' in html
        assert 'class="fd-toc-thumb"' in html

    def test_toc_scroll_spy_observes_headings_across_the_viewport(self, built):
        script = (built / "_static" / "fuma.js").read_text()
        assert 'anchor.querySelector("h1, h2, h3, h4, h5, h6")' in script
        assert 'anchor.querySelector("h1, h2, h3, h4, h5, h6") || anchor' in script
        assert "threshold: 0.9" in script
        assert "rootMargin:" not in script

    def test_toc_scroll_spy_marks_every_visible_item_active(self, built):
        script = (built / "_static" / "fuma.js").read_text()
        assert 'entry.item.classList.add("fd-active")' in script
        assert 'active[0].item.classList.add("fd-active")' not in script

    def test_escape_closes_the_search_dialog_on_the_first_press(self, built):
        script = (built / "_static" / "fuma.js").read_text()
        # `<input type=search>` eats the first Escape to clear itself, so the
        # dialog has to close on it explicitly.
        assert 'event.key === "Escape"' in script

    def test_tight_list_paragraphs_do_not_expand_item_spacing(self, built):
        stylesheet = (built / "_static" / "fuma.css").read_text()
        assert (".fd-prose ul.simple > li > p,\n.fd-prose ol.simple > li > p {\n  margin: 0;\n}") in stylesheet


class TestSteps:
    def test_directive_wraps_content_in_a_steps_container(self, built):
        assert 'class="fd-steps' in (built / "guide.html").read_text()

    def test_each_heading_becomes_a_step(self, built):
        html = (built / "guide.html").read_text()
        steps = html.split('class="fd-steps', 1)[1].split("</div>", 1)[0]
        assert steps.count('class="rubric"') == 2

    def test_step_bodies_are_preserved(self, built):
        html = (built / "guide.html").read_text()
        steps = html.split('class="fd-steps', 1)[1].split("</div>", 1)[0]
        assert "Pull it down" in steps

    @pytest.mark.parametrize(
        "extensions",
        [
            ["sphinx_design", "sphinx_fuma"],
            ["sphinx_fuma", "sphinx_design"],
            ["sphinx_design"],
        ],
    )
    def test_fuma_steps_and_sphinx_design_steps_render_together(self, tmp_path, extensions):
        pytest.importorskip("sphinx_design.steps")
        (tmp_path / "conf.py").write_text(f"extensions = {extensions!r}\nhtml_theme = 'fuma'\n")
        (tmp_path / "index.rst").write_text(
            """Steps
=====

.. fuma-steps::

   .. rubric:: Install Fuma

   Install the theme.

.. steps::
   :start: 3

   .. step:: Install Sphinx Design

      Install the extension.
"""
        )
        out = tmp_path / "_build"
        result = subprocess.run(
            [sys.executable, "-m", "sphinx", "-W", "-b", "html", str(tmp_path), str(out)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        html = (out / "index.html").read_text()
        assert 'class="fd-steps' in html
        design_steps = re.search(r"<ol\b[^>]*\bsd-steps\b[^>]*>", html)
        assert design_steps is not None
        assert 'start="3"' in design_steps[0]
        assert "Install the theme." in html
        assert "Install the extension." in html


class TestFiles:
    def test_directive_builds_a_tree(self, built):
        assert 'class="fd-files' in (built / "guide.html").read_text()

    def test_trailing_slash_and_children_mark_folders(self, built):
        html = (built / "guide.html").read_text()
        tree = html.split("fd-files", 1)[1]
        assert tree.count("fd-folder-entry") == 1
        assert tree.count("fd-file-entry") == 2

    def test_folder_slash_is_stripped_from_the_label(self, built):
        html = (built / "guide.html").read_text()
        assert ">src<" in html
        assert ">src/<" not in html


class TestColorPresets:
    def test_amber_matches_the_fumadocs_pairing(self):
        css = build_context({"theme_color_preset": "amber"})["fuma_css_overrides"]
        assert isinstance(css, str)
        assert "--color-fd-primary: #cc8b00;" in css
        assert "--color-fd-primary: #fff383;" in css

    def test_unknown_preset_changes_nothing(self):
        assert build_context({"theme_color_preset": "chartreuse"})["fuma_css_overrides"] == ""

    def test_default_is_the_neutral_greys(self):
        assert build_context({})["fuma_css_overrides"] == ""

    def test_explicit_variables_win_over_the_preset(self):
        css = build_context(
            {
                "theme_color_preset": "amber",
                "theme_dark_css_variables": {"color-fd-primary": "#ff0000"},
            }
        )["fuma_css_overrides"]
        assert isinstance(css, str)
        assert "--color-fd-primary: #ff0000;" in css
        assert "#fff383" not in css

    def test_preset_still_supplies_the_other_mode(self):
        css = build_context(
            {
                "theme_color_preset": "amber",
                "theme_dark_css_variables": {"color-fd-primary": "#ff0000"},
            }
        )["fuma_css_overrides"]
        assert isinstance(css, str)
        assert "--color-fd-primary: #cc8b00;" in css


class TestSystemFonts:
    def test_stylesheet_is_omitted(self, built_system_fonts):
        assert "fuma-fonts.css" not in (built_system_fonts / "index.html").read_text()

    def test_option_is_normalised(self):
        assert build_context({"theme_fonts": "system"})["fuma_fonts"] == "system"
        assert build_context({"theme_fonts": "nonsense"})["fuma_fonts"] == "bundled"
        assert build_context({})["fuma_fonts"] == "bundled"

    def test_sidebar_renders_the_toctree_caption_and_entries(self, built):
        html = (built / "index.html").read_text()
        assert 'class="fd-sidebar-caption">Guides<' in html
        assert 'href="guide.html"' in html

    def test_sidebar_lists_pages_not_headings(self, built):
        html = (built / "guide.html").read_text()
        sidebar = html.split('id="fd-sidebar"', 1)[1].split("</aside>", 1)[0]
        assert "First section" not in sidebar

    def test_active_page_is_marked_in_the_sidebar(self, built):
        assert "fd-link fd-current" in (built / "guide.html").read_text()

    def test_page_toc_uses_fragment_anchors(self, built):
        html = (built / "guide.html").read_text()
        assert 'href="#first-section"' in html
        assert 'href="#nested-section"' in html or 'href="#nested-heading"' in html

    def test_page_title_is_excluded_from_the_toc(self, built):
        html = (built / "guide.html").read_text()
        assert '<a href="#guide">' not in html

    def test_theme_options_reach_the_templates(self, built):
        html = (built / "guide.html").read_text()
        assert "https://github.com/example/demo" in html
        assert "https://example.com/blog" in html
        assert "--color-fd-primary: red;" in html

    def test_pagination_links_neighbouring_pages(self, built):
        assert 'class="fd-pagination"' in (built / "guide.html").read_text()

    def test_search_uses_searchlite_rather_than_its_own_index(self, built):
        assert (built / "_static" / "searchlite-index.json").is_file()
        assert not (built / "_static" / "fuma-search-index.json").exists()

    def test_theme_supplies_its_own_dialog(self, built):
        html = (built / "guide.html").read_text()
        assert 'id="fd-search-dialog"' in html
        # The bundled searchlite dialog would duplicate it.
        assert "searchlite-ui.js" not in html
