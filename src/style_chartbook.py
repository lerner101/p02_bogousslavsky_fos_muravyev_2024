"""Apply the project's presentation to the generated ChartBook Pages site."""

import csv
import os
import re
import shutil
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs"
SHORT_DATA_LABELS = {
    "iti_agreement_by_year": "ITI agreement",
    "replication_scorecard": "Scorecard",
}
NAV_GROUPS = {
    "Pipeline Charts": "Results",
    "Pipeline Dataframes": "Data",
    "Pipeline Models": "Models",
    "Pipeline Files": "Files",
}
EMOJI = re.compile(
    r"(?:[0-9#*]\ufe0f?\u20e3|[\U0001F000-\U0001FAFF\u2600-\u27BF]\ufe0f?)"
    r"(?:\u200d[\U0001F000-\U0001FAFF\u2600-\u27BF]\ufe0f?)*"
)
RASTER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
DIAGNOSTIC_CHARTS = {"scorecard", "validation_coverage"}
# Report figures shown on the Exhibits page as plain images, without a ChartBook chart
# page or dataframe: (id, section, name, description, committed path).
IMAGE_FIGURES = [
    ("figure2", "figures", "Figure 2: partial dependence on volume and volatility",
     "Predicted ITI rises with volume as in the paper; unlike the paper it is flat in volatility.",
     "_output/replication/figure2.png"),
    ("figure3", "figures", "Figure 3: surrogate decision trees",
     "A depth-3 tree explains 76% of our ITI; it splits first on illiquidity, the paper's on volume.",
     "_output/replication/figure3.png"),
    ("filing_car_13d", "diagnostics", "13D filing abnormal return",
     "Market-adjusted return jumps about 3% at our rebuilt 13D filing dates (n = 1,952).",
     "_output/13d_filing_car.png"),
    ("model_performance", "diagnostics", "Model performance against the paper",
     "Held-out ROC AUC, log loss and MAE of our ITI(13D) model against Table IA.6.",
     "_output/ml_model/model_performance.png"),
    ("heldout_diagnostics", "diagnostics", "Held-out score diagnostics",
     "Held-out ITI on trade and non-trade days, and held-out AUC by year.",
     "_output/ml_model/heldout_diagnostics.png"),
    ("score_agreement", "diagnostics", "Our ITI(13D) against the authors'",
     "Same stock-days outside training windows: clear positive relation, compressed range.",
     "_output/ml_model/score_agreement.png"),
    ("score_distributions", "diagnostics", "Score distributions",
     "Our scores are concentrated in a narrower range than the authors' on identical stock-days.",
     "_output/ml_model/score_distributions.png"),
    ("annual_comparison", "diagnostics", "Annual comparison with the authors' ITI",
     "Mean score and yearly correlation between our ITI(13D) and the authors'.",
     "_output/ml_model/annual_comparison.png"),
    ("earnings_comparison", "diagnostics", "Earnings response: our ITI against the authors'",
     "The Figure 4(a) regression run with both scores on the same stock-days.",
     "_output/ml_model/earnings_comparison.png"),
    ("figure4_combined", "diagnostics", "Figure 4: panels (a) to (c) combined",
     "The three event-study panels of Figure 4 on one page.",
     "_output/replication/figure4.png"),
    ("figure4c_preview", "diagnostics", "Preliminary Figure 4(c)",
     "Early news-day estimate with raw earnings dates and no control screen; close to the final.",
     "_output/figure_04c_preview.png"),
]
# Report order of every figure in each Exhibits section.
SECTION_ORDER = {
    "figures": ["figure1", "figure2", "figure3", "figure4a", "figure4b", "figure4c",
                "figureIA5", "update_hl_by_year"],
    "diagnostics": ["validation_coverage", "filing_car_13d", "scorecard", "model_performance",
                    "heldout_diagnostics", "score_agreement", "score_distributions",
                    "annual_comparison", "earnings_comparison", "figure4_combined",
                    "figure4c_preview"],
}
DECIMAL = re.compile(r"[+-]?\d+(?:\.\d+(?:[eE][+-]?\d+)?|[eE][+-]?\d+)")


def relative_url(target, page):
    return Path(os.path.relpath(target, page.parent)).as_posix()


def style_navigation(soup):
    for brand in soup.select("a.navbar-brand.logo"):
        brand["class"].append("iti-brand")
        brand.string = "ITI Replication"
    for caption in soup.select(".caption-text"):
        label = caption.get_text(strip=True)
        caption.string = NAV_GROUPS.get(label, label)
    for label in soup.select(".bd-sidebar-primary nav a, article .toctree-wrapper a, .prev-next-title"):
        if label.get_text(strip=True) == "Chart List":
            label.string = "Exhibits"
            continue
        identifier = label.find("code")
        if identifier is None or not label.get_text().startswith("Dataframe:"):
            continue
        name = label.get_text(" ", strip=True).partition(" - ")[2]
        dataset = identifier.get_text().rsplit(":", 1)[-1]
        label["title"] = name
        label.string = SHORT_DATA_LABELS.get(dataset, name.split(":", 1)[0] or dataset)
    # Chart source tags belong to the chart archive rather than every page's navigation.
    tag_cloud = soup.select_one(".bd-sidebar-primary .ablog__tagcloud")
    if tag_cloud is not None:
        tag_cloud.decompose()


def style_tables(soup):
    for table in soup.select("article table"):
        wrapper = table.parent
        if "pst-scrollable-table-container" not in wrapper.get("class", []):
            wrapper = table.wrap(soup.new_tag("div"))
        wrapper["class"] = [*wrapper.get("class", []), "iti-table"]
        if len(table.select("tr")) > 12:
            wrapper["class"].append("iti-table-long")
        wrapper["tabindex"] = "0"
        wrapper["role"] = "region"
        heading = table.find("caption") or table.find_previous(["h2", "h3", "h4"])
        if heading:
            wrapper["aria-label"] = heading.get_text(" ", strip=True).removesuffix(" #")
        else:
            wrapper["aria-label"] = "Table"


def chart_image(soup, src, alt, lazy=False):
    image = soup.new_tag("img", src=src, alt=alt, decoding="async")
    if lazy:
        image["loading"] = "lazy"
    return image


def style_chart(soup, page, asset, name):
    url = relative_url(asset, page)
    section = soup.select_one("article section#chart")
    if section is None or (embed := section.find("iframe")) is None:
        raise ValueError(f"Chart embed not found in {page}")
    frame = soup.new_tag("figure", attrs={"class": "iti-chart"})
    frame.append(chart_image(soup, url, name))
    embed.replace_with(frame)
    download = section.select_one("a.download")
    if download is not None:
        download.parent.decompose()
    link = soup.new_tag("a", href=url, attrs={"class": "iti-image-link"})
    link.string = "View full-size image"
    frame.insert_after(link)


def gallery_id(item):
    link = item.select_one(".ablog-post-title > a")
    return item.get("data-figure") or Path(urlsplit(link["href"]).path).stem.rsplit(".", 1)[-1]


def image_item(soup, page, asset, name, description, figure_id):
    """A gallery entry whose thumbnail and title open the PNG itself."""
    item = soup.new_tag("li", attrs={"class": "ablog-post", "data-figure": figure_id})
    title = soup.new_tag("p", attrs={"class": "ablog-post-title"})
    link = soup.new_tag("a", href=relative_url(asset, page))
    preview = soup.new_tag("span", attrs={"class": "iti-chart-preview"})
    preview.append(chart_image(soup, relative_url(asset, page), "", lazy=True))
    link.append(preview)
    link.append(name)
    title.append(link)
    excerpt = soup.new_tag("p", attrs={"class": "ablog-post-excerpt"})
    excerpt.string = description
    item.extend((title, excerpt))
    return item


def style_exhibits(soup, page, charts, tables, images):
    gallery = soup.select_one("article ul.postlist")
    if gallery is None:
        raise ValueError(f"Chart list not found in {page}")
    for heading in soup.find_all("h1"):
        if heading.contents and heading.contents[0] == "Chart List":
            heading.contents[0].replace_with("Exhibits")
    soup.title.string = soup.title.get_text().replace("Chart List", "Exhibits", 1)
    gallery["class"].append("iti-gallery")
    for link in gallery.select(".ablog-post-title > a"):
        chart_id = Path(urlsplit(link["href"]).path).stem.rsplit(".", 1)[-1]
        if chart_id not in charts:
            continue
        asset, name = charts[chart_id]
        link.string = name
        preview = soup.new_tag("span", attrs={"class": "iti-chart-preview"})
        preview.append(chart_image(soup, relative_url(asset, page), "", lazy=True))
        link.insert(0, preview)
    if len(gallery.select(".iti-chart-preview")) != len(charts):
        raise ValueError("The Chart List does not contain every registered image")

    jump = soup.new_tag("nav", attrs={"class": "iti-hero-links iti-exhibit-jump",
                                    "aria-label": "Exhibit sections"})
    gallery.insert_before(jump)
    sections = {}
    for title in ("Tables", "Figures", "Diagnostics"):
        target = title.lower()
        link = soup.new_tag("a", href=f"#{target}")
        link.string = title
        jump.append(link)
        section = soup.new_tag("section", id=target)
        heading = soup.new_tag("h2")
        heading.string = title
        section.append(heading)
        gallery.insert_before(section)
        sections[target] = section

    table_list = soup.new_tag("ul", attrs={"class": "iti-exhibit-tables"})
    sections["tables"].append(table_list)
    for target, entry in tables.items():
        row = soup.new_tag("li")
        link = soup.new_tag("a", href=relative_url(target, page))
        link.string = entry["name"]
        row.append(link)
        description = soup.new_tag("p")
        description.string = entry["description"]
        row.append(description)
        table_list.append(row)

    diagnostics = soup.new_tag("ul", attrs={"class": "iti-gallery"})
    sections["diagnostics"].append(diagnostics)
    for link in gallery.select(".ablog-post-title > a"):
        chart_id = Path(urlsplit(link["href"]).path).stem.rsplit(".", 1)[-1]
        if chart_id in DIAGNOSTIC_CHARTS:
            diagnostics.append(link.find_parent("li").extract())
    lists = {"figures": gallery, "diagnostics": diagnostics}
    for figure_id, (section, asset, name, description) in images.items():
        lists[section].append(image_item(soup, page, asset, name, description, figure_id))
    for section, items in lists.items():
        rank = {figure_id: i for i, figure_id in enumerate(SECTION_ORDER[section])}
        entries = items.find_all("li", recursive=False)
        if unknown := [gallery_id(li) for li in entries if gallery_id(li) not in rank]:
            raise ValueError(f"No report position for {', '.join(unknown)} in {section}")
        for item in sorted(entries, key=lambda li: rank[gallery_id(li)]):
            items.append(item.extract())
    sections["figures"].append(gallery.extract())


def style_result_table(soup, page, entry):
    glimpse = soup.select_one("article section#dataframe-glimpse")
    if glimpse is None:
        raise ValueError(f"Dataframe preview not found in {page}")
    heading = glimpse.find("h2")
    heading.contents[0].replace_with("Results")
    for element in list(heading.next_siblings):
        element.extract()
    back = soup.new_tag("a", href=relative_url(SITE / "cb/charts.html", page) + "#tables")
    back.string = "All tables"
    heading.insert_before(back)

    table = soup.new_tag("table", attrs={"class": "table iti-results"})
    header = soup.new_tag("thead")
    body = soup.new_tag("tbody")
    table.extend((header, body))
    with (ROOT / entry["path"]).open(newline="", encoding="utf-8") as stream:
        rows = csv.reader(stream)
        for index, values in enumerate(rows):
            row = soup.new_tag("tr")
            for value in values:
                cell = soup.new_tag("td") if index else soup.new_tag("th", scope="col")
                cell.string = value
                if index and DECIMAL.fullmatch(value):
                    cell.string = format(float(value), ".6g")
                    if cell.string != value:
                        cell["title"] = value
                row.append(cell)
            (body if index else header).append(row)
    glimpse.append(table)


def style_home(soup, project):
    title = soup.select_one("article h1")
    hero = title.wrap(soup.new_tag("header", attrs={"class": "iti-hero"}))
    intro = soup.new_tag("p")
    intro.string = project["description"]
    hero.append(intro)
    links = soup.new_tag("nav", attrs={"class": "iti-hero-links", "aria-label": "Explore the project"})
    old_charts = soup.select_one("article ul.postlist a")
    for label, href in [
        ("Browse exhibits", "cb/charts.html"),
        ("Project notes", "project_overview.html"),
    ]:
        link = soup.new_tag("a", href=href)
        link.string = label
        links.append(link)
    hero.append(links)
    if old_charts is not None:
        old_charts.find_parent("ul", class_="postlist").decompose()


def main():
    manifest = tomllib.loads((ROOT / "chartbook.toml").read_text(encoding="utf-8"))
    assets = SITE / "_static" / "iti-charts"
    assets.mkdir(exist_ok=True)
    charts = {}
    for chart_id, entry in manifest["charts"].items():
        source = ROOT / entry["path"]
        if source.suffix.lower() in RASTER_EXTENSIONS:
            destination = assets / f"{chart_id}{source.suffix.lower()}"
            shutil.copyfile(source, destination)
            charts[chart_id] = (destination, entry["name"])
    images = {}
    for figure_id, section, name, description, path in IMAGE_FIGURES:
        destination = assets / f"{figure_id}.png"
        shutil.copyfile(ROOT / path, destination)
        images[figure_id] = (section, destination, name, description)

    stylesheet = SITE / "_static" / "iti.css"
    if not stylesheet.is_file():
        raise FileNotFoundError(stylesheet)
    table_pages = {path.stem: path for path in SITE.glob("cb/dataframes/*/*.html")}
    table_ids = sorted(
        (key for key in manifest["dataframes"] if re.fullmatch(r"table[0-9]+", key)),
        key=lambda key: int(key.removeprefix("table")),
    )
    tables = {table_pages[key]: manifest["dataframes"][key] for key in table_ids}
    rendered = set()
    for path in SITE.rglob("*.html"):
        if path.relative_to(SITE).parts[0] in {"_static", "_downloads", "_sources"}:
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        if soup.head is None:
            continue
        for node in soup.find_all(string=EMOJI):
            if node.parent.name not in {"script", "style"}:
                node.replace_with(EMOJI.sub("", node))
        soup.head.append(soup.new_tag("link", rel="stylesheet", href=relative_url(stylesheet, path)))
        style_navigation(soup)
        if path == SITE / "index.html":
            style_home(soup, manifest["project"])
        elif path == SITE / "cb" / "charts.html":
            style_exhibits(soup, path, charts, tables, images)
        elif path in tables:
            style_result_table(soup, path, tables[path])
        elif path.parent == SITE / "cb" / "charts":
            chart_id = path.stem.rsplit(".", 1)[-1]
            if chart_id in charts:
                style_chart(soup, path, *charts[chart_id])
                rendered.add(chart_id)
        style_tables(soup)
        path.write_text(str(soup), encoding="utf-8")
    if missing := charts.keys() - rendered:
        raise ValueError(f"Chart pages not found: {', '.join(sorted(missing))}")


if __name__ == "__main__":
    main()
