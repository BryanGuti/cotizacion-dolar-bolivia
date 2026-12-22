import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


class AssetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        element_id = attributes.get("id")
        if element_id:
            self.ids.add(element_id)

        if tag == "a" and attributes.get("href"):
            self.links.append(attributes["href"])

        if tag == "script" and attributes.get("src"):
            self.assets.append(attributes["src"])
        elif tag == "link" and attributes.get("href"):
            if attributes.get("rel") in {"stylesheet", "icon"}:
                self.assets.append(attributes["href"])


class TestFrontendContract(unittest.TestCase):
    def parse_page(self, relative_path):
        page = FRONTEND / relative_path
        parser = AssetParser()
        parser.feed(page.read_text(encoding="utf-8"))
        return page, parser

    def test_dashboard_assets_exist(self):
        page, parser = self.parse_page("index.html")
        for asset in parser.assets:
            parsed = urlparse(asset)
            if parsed.scheme or parsed.netloc:
                continue
            target = (page.parent / parsed.path).resolve()
            self.assertTrue(target.is_file(), f"Missing asset: {asset}")

        for link in parser.links:
            parsed = urlparse(link)
            if parsed.scheme or parsed.netloc or parsed.path.startswith("#"):
                continue
            target = (page.parent / parsed.path).resolve()
            if not parsed.path:
                target = page
            self.assertTrue(target.is_file(), f"Broken local link: {link}")

        index = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertRegex(
            index,
            r"chart\.js@\d+\.\d+\.\d+/dist/chart\.umd\.min\.js",
        )

    def test_dashboard_control_contract(self):
        index = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-operation="buy"', index)
        self.assertIn('data-operation="sell"', index)
        self.assertIn(">Comprar</button>", index)
        self.assertIn(">Vender</button>", index)
        self.assertIn('id="entity-display-toggle"', index)
        self.assertIn('class="segmented-control display-switch"', index)
        self.assertIn('data-display="money"', index)
        self.assertIn('data-display="percentage"', index)
        self.assertIn(">Bs.</button>", index)
        self.assertIn(">%</button>", index)
        self.assertNotIn("entity-list-header__columns", index)
        self.assertNotIn('data-mode-toggle="grouping"', index)
        self.assertNotIn(">Agrupados</button>", index)
        self.assertIn('id="compare-open"', index)
        self.assertIn(">Calcular</button>", index)
        self.assertIn('aria-describedby="quote-date-status"', index)
        self.assertIn('id="compare-modal"', index)
        self.assertIn('data-calculator-mode="calculate"', index)
        self.assertIn('data-calculator-mode="compare"', index)
        self.assertIn('data-calculator-operation="buy"', index)
        self.assertIn('data-calculator-operation="sell"', index)
        self.assertIn('id="calculator-compare-field"', index)
        self.assertIn('id="usd-amount"', index)
        self.assertIn('type="text"', index)
        self.assertIn('inputmode="decimal"', index)
        self.assertNotIn('step="0.01"', index)
        self.assertNotIn("Comparar esta entidad", index)
        self.assertIn('id="header-updated-at"', index)
        self.assertIn('class="header__updated-date"', index)
        self.assertIn('class="header__updated-time"', index)
        self.assertIn('id="official-rate-open"', index)
        self.assertIn('class="official-rate__overlay"', index)
        self.assertIn('id="official-modal"', index)
        self.assertIn('id="official-modal-close"', index)
        self.assertIn('id="official-chart-status"', index)
        self.assertIn('data-chart-scope="entity"', index)
        self.assertIn('data-chart-scope="official"', index)
        for canvas_id in (
            "official-rates-chart",
            "official-money-chart",
            "official-percentage-chart",
        ):
            self.assertIn(f'id="{canvas_id}"', index)
        self.assertNotIn("Actualizado:", index)
        self.assertNotIn(">Comprar USD</button>", index)
        self.assertNotIn(">Vender USD</button>", index)
        self.assertNotIn("header__navigation", index)

        script = (FRONTEND / "js/app.js").read_text(encoding="utf-8")
        self.assertIn("function groupEntitiesByDifference", script)
        self.assertNotIn('grouping: "grouped"', script)
        self.assertNotIn("function handleGroupingChange", script)
        self.assertIn("function formatHeaderDateTime", script)
        self.assertIn("function openCalculatorModal", script)
        self.assertIn("function closeCalculatorModal", script)
        self.assertIn("function renderCalculator", script)
        self.assertIn("function normalizeCalculatorAmount", script)
        self.assertIn("function parseCalculatorAmount", script)
        self.assertIn('button[data-calculator-mode]', script)
        self.assertIn('button[data-calculator-operation]', script)
        self.assertIn("button.dataset.operation", script)
        self.assertIn("button.dataset.display === state.display", script)
        self.assertIn("function renderEntityRate", script)
        self.assertIn("entity-rate__label", script)
        self.assertIn("data-rate-type", script)
        self.assertIn("function loadOfficialChartData", script)
        self.assertIn("function openOfficialModal", script)
        self.assertIn("function closeOfficialModal", script)
        self.assertIn("function animateCardReorder", script)
        self.assertIn("function animateChangedDisplayValues", script)
        self.assertIn('setProperty(\n        "--switch-index"', script)
        self.assertIn("REORDER_ANIMATION_MS = 920", script)
        self.assertIn(
            "renderEntityList();\n    animateCardReorder(previousPositions);\n}",
            script,
        )

        styles = (FRONTEND / "css/styles.css").read_text(encoding="utf-8")
        self.assertIn(".entity-group__title{", styles)
        self.assertIn("border-left:4px solid var(--accent-official)", styles)
        self.assertIn("font-weight:600;white-space:nowrap", styles)
        self.assertNotIn(".control-group--grouping", styles)
        self.assertNotIn(".entity-list-header__columns", styles)
        self.assertIn(
            ".control-group--operation .segmented-control__button.is-active", styles
        )
        self.assertIn(
            ".control-group--operation .segmented-control{flex-direction:row}", styles
        )
        self.assertIn(".display-switch{width:auto;flex-shrink:0;flex-direction:row}", styles)
        self.assertIn(".display-switch .segmented-control__button.is-active", styles)
        self.assertIn("var(--accent-compared)", styles)
        self.assertIn(".entity-rate__label{display:block", styles)
        self.assertNotIn(".mobile-date-picker__trigger-icon{position:absolute", styles)
        self.assertIn(".control-group--date input.quote-date__desktop{display:none", styles)
        self.assertIn(".mobile-date-picker{position:relative;display:grid", styles)
        self.assertIn(".mobile-date-picker{position:static}", styles)
        self.assertIn(".control-group--operation{grid-column:1/-1}", styles)
        self.assertIn(".control-group--compare,.control-group--date{grid-column:auto", styles)
        self.assertIn(".mobile-date-picker__panel{position:absolute", styles)
        self.assertIn(".mobile-date-picker__day{display:grid;width:min(100%,2.25rem)", styles)
        self.assertIn("aspect-ratio:1", styles)
        self.assertIn(".modal--compare .modal__container{", styles)
        self.assertIn(".calculator__switch{", styles)
        self.assertIn(".calculator__switch::before{", styles)
        self.assertIn(".calculator__switch--primary{", styles)
        self.assertIn(".calculator__switch--operation{", styles)
        self.assertIn(".official-rate__overlay{", styles)
        self.assertIn("--switch-index,0)", styles)
        self.assertIn("transition:left 400ms", styles)
        self.assertIn(".entity-card.is-reordering{", styles)
        self.assertIn("@keyframes display-value-flash{", styles)
        self.assertIn(".is-display-updated{", styles)

        self.assertFalse((FRONTEND / "pages" / "compare.html").exists())
        self.assertFalse((FRONTEND / "js" / "compare.js").exists())

    def test_dashboard_script_dom_references_exist(self):
        _, parser = self.parse_page("index.html")
        script = (FRONTEND / "js/app.js").read_text(encoding="utf-8")
        referenced_ids = set(re.findall(
            r'getElementById\(["\']([^"\']+)["\']\)',
            script,
        ))
        self.assertTrue(referenced_ids)
        self.assertEqual(referenced_ids - parser.ids, set())

    def test_history_urls_are_relative_to_frontend_data_root(self):
        source = (FRONTEND / "js/data.js").read_text(encoding="utf-8")
        self.assertIn('new URL("../data/current.json", SCRIPT_DIRECTORY)', source)
        self.assertIn('new URL("../data/history/", SCRIPT_DIRECTORY)', source)
        self.assertNotIn('`/data/history/', source)
        self.assertIn("function buildOfficialHistorySeries", source)
        self.assertIn("function loadOfficialChartData", source)
        self.assertIn("    loadOfficialChartData,", source)

    def test_assets_and_data_resolve_under_a_github_pages_project_path(self):
        project_url = "https://example.github.io/dolar-bolivia/"
        index_url = urljoin(project_url, "index.html")

        for asset in ("./css/styles.css", "./js/data.js"):
            page_url = index_url
            resolved = urljoin(page_url, asset)
            self.assertTrue(
                urlparse(resolved).path.startswith("/dolar-bolivia/"),
                f"Asset escaped the Pages project base path: {resolved}",
            )
            local_path = FRONTEND / urlparse(resolved).path.removeprefix(
                "/dolar-bolivia/"
            )
            self.assertTrue(local_path.is_file(), f"Missing asset: {asset}")

        data_script_url = urljoin(index_url, "./js/data.js")
        script_directory = urljoin(data_script_url, ".")
        current_url = urljoin(script_directory, "../data/current.json")
        history_paths = sorted((FRONTEND / "data/history").glob("*/*.jsonl"))
        for resolved in (
            current_url,
            *(
                urljoin(
                    script_directory,
                    f"../data/history/{path.relative_to(FRONTEND / 'data/history')}",
                )
                for path in history_paths
            ),
        ):
            self.assertTrue(
                urlparse(resolved).path.startswith("/dolar-bolivia/"),
                f"Data URL escaped the Pages project base path: {resolved}",
            )
            local_path = FRONTEND / urlparse(resolved).path.removeprefix(
                "/dolar-bolivia/"
            )
            self.assertTrue(local_path.is_file(), f"Missing data resource: {resolved}")

        _, home_parser = self.parse_page("index.html")
        self.assertTrue(
            {"rates-chart", "money-chart", "percentage-chart"}.issubset(
                home_parser.ids
            ),
            "The dashboard must retain all three historical chart canvases.",
        )


if __name__ == "__main__":
    unittest.main()
