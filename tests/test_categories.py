from screentracker.analytics.categories import Categorizer
from screentracker.config.defaults import default_settings


def cat():
    return Categorizer(default_settings())


def test_app_rules():
    c = cat()
    assert c.categorize("Visual Studio Code", "code") == "Development"
    assert c.categorize("Terminal", "org.gnome.Terminal") == "Development"
    assert c.categorize("Files", "org.gnome.Nautilus") == "System"
    assert c.categorize("Spotify", "spotify") == "Entertainment"
    assert c.categorize("Some Random App", "random") == "Uncategorized"


def test_browser_titles_refine_category():
    c = cat()
    assert c.categorize("Firefox", "firefox", "Funny cats - YouTube — Mozilla Firefox") == "Entertainment"
    assert c.categorize("Google Chrome", "google-chrome", "Pull requests · GitHub") == "Development"
    assert c.categorize("Firefox", "firefox", "Project plan - Google Docs") == "Productivity"
    assert c.categorize("Firefox", "firefox", "New Tab") == "Browsing"


def test_title_rules_do_not_apply_to_non_browsers():
    c = cat()
    assert c.categorize("Visual Studio Code", "code", "youtube_downloader.py") == "Development"


def test_regex_rule_and_types():
    s = default_settings()
    s["category_rules"].insert(0, {"field": "app", "pattern": "re:^my(app|tool)$", "category": "Games"})
    c = Categorizer(s)
    assert c.categorize("mytool") == "Games"
    assert c.category_type("Games") == "distracting"
    assert c.category_type("Development") == "productive"
