"""Read public, project-maintained PyPI HTML descriptions. No package installs."""

from html.parser import HTMLParser
from urllib.request import Request, urlopen
from time import sleep
import re

PROJECTS = "openmdao salib pymoo uncertainties pint scikit-fem rayoptics poppy pyvista gmsh sgp4 astropy pybamm cantera pycalphad".split()


class Description(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            if self.depth or dict(attrs).get("class") == "project-description__content":
                self.depth += 1

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)


if __name__ == "__main__":
    for project in PROJECTS:
        url = f"https://pypi.org/project/{project}/"
        with urlopen(
            Request(url, headers={"User-Agent": "mechspc-research/0.1"}), timeout=20
        ) as response:
            page = response.read().decode()
        parser = Description()
        parser.feed(page)
        description = " ".join(" ".join(parser.parts).split())
        if not description:
            raise ValueError(f"Missing project description at {url}")
        version = re.search(r'<h1 class="project-header__name">\s*([^<]+)', page)
        print(
            version[1].strip() if version else project,
            url,
            description[:1000],
            flush=True,
        )
        sleep(0.4)
