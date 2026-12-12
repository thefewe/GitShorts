"""GitShorts (Kivy) - feed vertical de repositorios do GitHub, estilo Shorts.

Deslize para cima/baixo, toque duas vezes para salvar.
Teste no PC:  pip install kivy  &&  python main.py
Android:      veja o README.md (buildozer).
"""
import base64
import json
import math
import os
import random
import re
import time
import webbrowser
from urllib.parse import urlencode

try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except Exception:
    pass

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.network.urlrequest import UrlRequest
from kivy.storage.jsonstore import JsonStore
from kivy.graphics import Color, Ellipse, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.loader import Loader
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.stacklayout import StackLayout
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.animation import Animation
from kivy.utils import get_color_from_hex as hexc, platform

# linguagem -> (fundo, texto)
LANG = {
    "JavaScript": ("#f7df1e", "#1a1a1a"), "TypeScript": ("#3178c6", "#ffffff"),
    "Python": ("#3b6fb6", "#ffe873"), "C": ("#3a3f5c", "#ffffff"),
    "C++": ("#e5326f", "#ffffff"), "Rust": ("#ff7a3d", "#1a0f08"),
    "Go": ("#00add8", "#06222b"), "C#": ("#2fa04a", "#ffffff"),
    "Java": ("#c9772b", "#ffffff"), "Zig": ("#f7a41d", "#1a1208"),
    "Lua": ("#2c2d72", "#ffffff"), "Shell": ("#89e051", "#10240a"),
    "Outro": ("#8a5cf6", "#ffffff"),
}
FILTERS = ["Para voce", "Todos", "Novos", "Salvos", "Python", "JavaScript", "TypeScript", "C", "C++",
           "Rust", "Go", "Java", "C#", "Lua", "Zig", "Shell"]

WHITE, BTN = (1, 1, 1, 1), (1, 1, 1, 0.14)
BANDS = [(50, 150), (150, 400), (400, 1000), (1000, 3000), (3000, 10000), (10000, 40000), (40000, 600000)]


def map_items(items):
    return [dict(n=x["full_name"], d=x.get("description"), l=x.get("language") or "Outro",
                 s=x["stargazers_count"], f=x["forks_count"], u=x["html_url"], t=x.get("topics") or [])
            for x in items]


def fmt(n):
    n = int(n or 0)
    return ("%.1fk" % (n / 1000)).replace(".0k", "k") if n >= 1000 else str(n)


STOP = set("this that with from your have will into more than them their what when which about using used make made fast simple small tool tools library libraries based open source code project para com uma uns que dos das mais como seu sua isso esta este sobre feito usando github the and for you are not can all one has its any via".split())


def kws(r):
    words = [w for w in re.split(r"[^a-z0-9]+", (r["n"].split("/")[1] + " " + (r.get("d") or "")).lower())
             if len(w) >= 4 and w not in STOP]
    return list(dict.fromkeys(list(r.get("t") or []) + words))[:12]


def learn(P, r, d):
    """Aprende o gosto: linguagem e palavras/topicos do repositorio ganham ou perdem peso."""
    if not r:
        return
    P["wl"][r["l"]] = P["wl"].get(r["l"], 0) + d
    for k in kws(r):
        P["wk"][k] = P["wk"].get(k, 0) + d * 0.6
    if len(P["wk"]) > 400:
        keep = sorted(P["wk"], key=lambda k: -abs(P["wk"][k]))[:300]
        P["wk"] = {k: P["wk"][k] for k in keep}
    for o in (P["wl"], P["wk"]):
        for k in o:
            o[k] *= 0.995


def score(P, r):
    s = P["wl"].get(r["l"], 0) + math.log10((r.get("s") or 1) + 10) * 0.3
    s += sum(P["wk"].get(k, 0) * 0.5 for k in kws(r))
    if r["n"] in P["seen"]:
        s -= 50
    return s


def rank(P, items):
    return sorted(items, key=lambda r: -score(P, r))


def top_k(o, n):
    return [k for k in sorted(o, key=lambda k: -o[k]) if o[k] > 0.5 and k != "Outro"][:n]


def gen_code():
    a = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    t = "".join(random.SystemRandom().choice(a) for _ in range(12))
    return "GS-%s-%s-%s" % (t[:4], t[4:8], t[8:])


def open_url(url):
    if platform == "android":
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            act.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
            return
        except Exception:
            pass
    webbrowser.open(url)


def tin(**kw):
    kw.setdefault("background_color", (1, 1, 1, 0.1))
    kw.setdefault("foreground_color", WHITE)
    kw.setdefault("cursor_color", WHITE)
    kw.setdefault("hint_text_color", (1, 1, 1, 0.4))
    return TextInput(**kw)


def lab(text, size, color, bold=False, max_lines=0):
    l = Label(text=text, font_size=sp(size), bold=bold, color=color, halign="left",
              valign="top", size_hint_y=None, max_lines=max_lines)
    l.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    l.bind(texture_size=lambda w, s: setattr(w, "height", s[1]))
    return l


def grad_tex(top, bottom):
    """Textura 1xN com degrade vertical (bottom na base, top no alto)."""
    n = 64
    buf = bytearray()
    for y in range(n):
        t = y / (n - 1)
        for i in range(4):
            v = top[i] * t + bottom[i] * (1 - t)
            buf.append(int(max(0, min(1, v)) * 255))
    tex = Texture.create(size=(1, n), colorfmt="rgba")
    tex.blit_buffer(bytes(buf), colorfmt="rgba", bufferfmt="ubyte")
    tex.wrap = "clamp_to_edge"
    return tex


class Fade(Widget):
    """Sombra suave no topo para os chips ficarem legiveis."""

    def __init__(self, **kw):
        super().__init__(size_hint=(1, None), height=dp(150), pos_hint={"top": 1}, **kw)
        with self.canvas:
            Color(1, 1, 1, 1)
            self.r = Rectangle(texture=grad_tex((0, 0, 0, 0.6), (0, 0, 0, 0)))
        self.bind(pos=self._u, size=self._u)

    def _u(self, *_):
        self.r.pos, self.r.size = self.pos, self.size


class Pill(Label):
    def __init__(self, text, bg, fg, **kw):
        super().__init__(text=text, color=fg, font_size=sp(13), bold=True, size_hint=(None, None), **kw)
        with self.canvas.before:
            Color(*bg)
            self._r = RoundedRectangle(radius=[dp(13)])
        self.bind(pos=self._u, size=self._u, texture_size=self._fit)

    def _fit(self, *_):
        self.size = (self.texture_size[0] + dp(22), dp(28))

    def _u(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


class RBtn(ButtonBehavior, Label):
    """Botao arredondado, com efeito ao tocar."""

    def __init__(self, text, bg, fg, **kw):
        kw.setdefault("font_size", sp(15))
        super().__init__(text=text, color=fg, bold=True, **kw)
        self.bgc = bg
        with self.canvas.before:
            self._c = Color(*bg)
            self._r = RoundedRectangle(radius=[dp(14)])
        self.bind(pos=self._u, size=self._u, state=self._st)

    def _st(self, *_):
        self._c.a = self.bgc[3] * (0.6 if self.state == "down" else 1)

    def _u(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


class RoundImg(Widget):
    """Imagem do repositorio com cantos arredondados e fade ao carregar."""

    def __init__(self, url, **kw):
        super().__init__(size_hint_y=None, **kw)
        self.bind(width=lambda w, v: setattr(w, "height", v * 630 / 1200))
        with self.canvas:
            Color(0, 0, 0, 0.18)
            self._bg = RoundedRectangle(radius=[dp(18)])
            self._cc = Color(1, 1, 1, 0)
            self._im = RoundedRectangle(radius=[dp(18)])
        self.bind(pos=self._u, size=self._u)
        self._p = Loader.image(url)
        self._p.bind(on_load=self._ld)
        if getattr(self._p, "loaded", False):
            self._ld()

    def _ld(self, *_):
        img = getattr(self._p, "image", None)
        if img is not None and img.texture:
            self._im.texture = img.texture
            Animation(a=1, d=0.3).start(self._cc)

    def _u(self, *_):
        for r in (self._bg, self._im):
            r.pos, r.size = self.pos, self.size


DANGER = (0.86, 0.27, 0.27, 0.92)
GREEN = (0.18, 0.62, 0.38, 0.95)


def btn(text, kind="glass", cb=None, h=44, **kw):
    """Botao padrao das telas de conta/token: primary (branco), glass (translucido) ou danger (vermelho)."""
    bg, fg = {"primary": ((1, 1, 1, 0.95), hexc("#111111")), "glass": (BTN, WHITE),
              "danger": (DANGER, WHITE)}[kind]
    b = RBtn(text, bg, fg, size_hint_y=None, height=dp(h), **kw)
    if cb:
        b.bind(on_release=lambda *_: cb())
    return b


def mk(text, size=14, color=(1, 1, 1, 1), h=None, **kw):
    """Label com markup, quebra de linha e altura ajustada ao texto."""
    l = Label(text=text, markup=True, font_size=sp(size), color=color, halign="left", valign="middle",
              size_hint_y=None, **kw)
    l.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    if h:
        l.height = dp(h)
    else:
        l.bind(texture_size=lambda w, sz: setattr(w, "height", sz[1] + dp(2)))
    return l


def section(text):
    return mk("[b]%s[/b]" % text.upper(), 11, (1, 1, 1, 0.45), h=22)


class Avatar(Widget):
    def __init__(self, text, color, **kw):
        super().__init__(size_hint=(None, None), size=(dp(58), dp(58)), **kw)
        with self.canvas:
            Color(*color)
            self._e = Ellipse()
        self._l = Label(text=text, bold=True, font_size=sp(20), color=WHITE)
        self.add_widget(self._l)
        self.bind(pos=self._u, size=self._u)

    def _u(self, *_):
        self._e.pos, self._e.size = self.pos, self.size
        self._l.pos, self._l.size = self.pos, self.size


class Stat(BoxLayout):
    def __init__(self, num, label, **kw):
        super().__init__(orientation="vertical", padding=dp(6), size_hint_y=None, height=dp(66), **kw)
        with self.canvas.before:
            Color(1, 1, 1, 0.08)
            self._r = RoundedRectangle(radius=[dp(14)])
        self.bind(pos=self._u, size=self._u)
        self.add_widget(Label(text=str(num), bold=True, font_size=sp(22), color=WHITE))
        self.add_widget(Label(text=label, font_size=sp(11), color=(1, 1, 1, 0.6)))

    def _u(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


class Field(BoxLayout):
    """Campo de texto arredondado (opcionalmente senha ou varias linhas)."""

    def __init__(self, text="", hint="", password=False, multiline=False, height=46, **kw):
        super().__init__(size_hint_y=None, height=dp(height), **kw)
        with self.canvas.before:
            Color(1, 1, 1, 0.09)
            self._r = RoundedRectangle(radius=[dp(14)])
        self.bind(pos=self._u, size=self._u)
        self.input = TextInput(
            text=text, hint_text=hint, password=password, multiline=multiline,
            background_normal="", background_active="", background_color=(0, 0, 0, 0),
            foreground_color=WHITE, cursor_color=WHITE, hint_text_color=(1, 1, 1, 0.4),
            font_size=sp(14), padding=(dp(14), dp(13) if not multiline else dp(10), dp(12), dp(6)),
            write_tab=False)
        self.add_widget(self.input)

    def _u(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


class SearchBox(BoxLayout):
    """Campo de busca digitavel (Enter pesquisa por topico)."""

    def __init__(self, text="", **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(0, 0, 0, 0.42)
            self._r = RoundedRectangle(radius=[dp(20)])
        self.bind(pos=self._u, size=self._u)
        self.input = TextInput(
            text=text, multiline=False, hint_text="Buscar por topico (ex.: gamedev)",
            background_normal="", background_active="", background_color=(0, 0, 0, 0),
            foreground_color=WHITE, cursor_color=WHITE, hint_text_color=(1, 1, 1, 0.5),
            font_size=sp(14), padding=(dp(16), dp(11), dp(12), dp(6)), write_tab=False)
        self.add_widget(self.input)

    def _u(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


class Card(FloatLayout):
    def __init__(self, repo, feed, **kw):
        super().__init__(size_hint=(None, None), **kw)
        self.repo, self.feed = repo, feed
        self.badge = self.why = None
        bg, fg = LANG.get(repo["l"], LANG["Outro"])
        self.bg, self.fg = hexc(bg), hexc(fg)
        dark = [c * 0.6 for c in self.bg[:3]] + [1]
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self.rect = Rectangle(texture=grad_tex(self.bg, dark), pos=self.pos, size=self.size)
        self.bind(pos=self._upd, size=self._upd)
        P = feed.app.P

        self.add_widget(Label(text=repo["l"], font_size=sp(150), bold=True, color=self.fg[:3] + [0.09],
                              pos_hint={"x": -0.05, "center_y": 0.62}))
        self.badge = Pill("Visto" if repo["n"] in P["seen"] else "Novo", self.fg[:3] + [0.2], self.fg)
        self.add_widget(self.badge)
        if feed.filter == "Para voce":
            m = ([repo["l"]] if P["wl"].get(repo["l"], 0) > 0.5 else []) + \
                [k for k in kws(repo) if P["wk"].get(k, 0) > 0.5]
            if m:
                self.why = Pill("Porque voce curte: " + " | ".join(m[:3]), (0, 0, 0, 0.25), self.fg)
                self.add_widget(self.why)

        col = BoxLayout(orientation="vertical", spacing=dp(10), padding=(dp(20), dp(150), dp(20), dp(26)))
        col.add_widget(Widget())
        col.add_widget(RoundImg("https://opengraph.githubassets.com/1/" + repo["n"]))
        owner, name = repo["n"].split("/", 1)
        col.add_widget(lab(owner + " /", 16, self.fg[:3] + [0.7]))
        col.add_widget(lab(name, 38, self.fg, bold=True))
        col.add_widget(lab(repo.get("d") or "Sem descricao.", 17, self.fg[:3] + [0.92], max_lines=4))

        pills = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(8))
        pills.add_widget(Pill(repo["l"], self.fg, self.bg))
        soft = self.fg[:3] + [0.2]
        pills.add_widget(Pill("%s estrelas" % fmt(repo["s"]), soft, self.fg))
        pills.add_widget(Pill("%s forks" % fmt(repo["f"]), soft, self.fg))
        pills.add_widget(Widget())
        col.add_widget(pills)

        row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        self.save_btn = RBtn("Salvo" if feed.is_saved(repo) else "Salvar", self.fg, self.bg)
        self.save_btn.bind(on_release=lambda *_: feed.toggle_save(repo))
        row.add_widget(self.save_btn)
        for text, cb in (("README", lambda *_: feed.app.show_readme(repo)),
                         ("Abrir", lambda *_: feed.open_repo(repo))):
            b = RBtn(text, self.fg[:3] + [0.2], self.fg)
            b.bind(on_release=cb)
            row.add_widget(b)
        col.add_widget(row)
        self.add_widget(col)
        self._upd()

    def _upd(self, *_):
        self.rect.pos, self.rect.size = self.pos, self.size
        if self.badge:
            self.badge.pos = (self.x + dp(20), self.top - dp(112) - self.badge.height)
            if self.why:
                self.why.pos = (self.x + dp(20), self.badge.y - dp(8) - self.why.height)


class Feed(FloatLayout):
    """Controla a lista, os filtros e o carregamento sem fim."""

    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.all = []
        self.status, self.empty = "loading", None
        self.rbusy, self.rwait = False, 0
        self.filter, self.q, self.idx = "Todos", "", 0
        self.src, self.card = {}, None
        self.fy, self.novos, self.fy_i = [], {}, 0
        self._cur, self._ev, self._t0 = None, None, 0
        self.bind(size=self._resize)

    # ---- dados ----
    def is_saved(self, r):
        return r["n"] in self.app.P["saved"]

    def saved_map(self):
        return self.app.P["saved"]

    def toggle_save(self, r):
        m = self.app.P["saved"]
        had = r["n"] in m
        if had:
            del m[r["n"]]
        else:
            m[r["n"]] = r
        learn(self.app.P, r, -4 if had else 4)
        self.app.save_profile()
        if self.card and self.card.repo["n"] == r["n"]:
            self.card.save_btn.text = "Salvar" if had else "Salvo"

    def open_repo(self, r):
        learn(self.app.P, r, 3)
        self.app.save_profile()
        open_url(r["u"])

    def view(self):
        if self.filter == "Salvos":
            return list(self.saved_map().values())
        if self.filter == "Para voce":
            return self.fy
        if self.q or self.filter == "Todos":
            return self.all
        if self.filter == "Novos":
            return [r for r in self.all if r["n"] not in self.novos]
        return [r for r in self.all if r["l"] == self.filter]

    def set_filter(self, f):
        P = self.app.P
        if f == "Novos":
            self.novos = dict(P["seen"])
        if f == "Para voce":
            self.fy, self.fy_i = rank(P, self.all), 0
        self.filter, self.idx = f, 0
        self.show(0)
        if f != "Salvos" and len(self.view()) < 150:
            self.load_more()

    def reset(self):
        self.fy, self.novos, self.q, self.filter, self.idx = [], {}, "", "Todos", 0
        self.show(0)

    def search(self, term):
        term = term.strip().lower()
        if not term:
            return
        self.q, self.filter, self.idx = term, "Todos", 0
        s = self.src["q:" + term] = dict(page=0, max=None, done=False, busy=False, wait=0, seen=1)

        def ok(items):
            self.all = items
            self.show(0)

        def fail():
            s["done"] = True
            self.app.toast("Nao consegui buscar no GitHub agora.")
            self.all, self.status = [], "ok"
            self.show(0)

        self.fetch_page("topic:" + term, s, ok, fail)

    def clear_search(self):
        self.q, self.all, self.status = "", [], "loading"
        self.src.pop("Todos", None)
        self.set_filter("Todos")
        self.load_more()

    def fetch_page(self, bq, s, ok, fail):
        p = s["page"] + 1
        qs = bq + (" stars:<=%d" % s["max"] if s["max"] is not None else "")
        s["busy"] = True
        url = "https://api.github.com/search/repositories?" + urlencode(
            dict(q=qs, sort="stars", order="desc", per_page=100, page=p))

        def good(req, res):
            s["busy"] = False
            items = res.get("items", []) if isinstance(res, dict) else []
            s["page"] = p
            if len(items) < 100:
                s["done"] = True
            elif p >= 10:  # a API entrega no maximo 1000 por consulta: recomeca abaixo da ultima contagem
                last = items[-1]["stargazers_count"]
                s["max"] = last - 1 if (s["max"] is not None and last >= s["max"]) else last
                s["page"] = 0
                if s["max"] < 1:
                    s["done"] = True
            ok([dict(n=x["full_name"], d=x.get("description"), l=x.get("language") or "Outro",
                     s=x["stargazers_count"], f=x["forks_count"], u=x["html_url"],
                     t=x.get("topics") or []) for x in items])

        def bad(req, err):
            s["busy"] = False
            fail()

        UrlRequest(url, req_headers=self.app.headers(), on_success=good,
                   on_failure=bad, on_error=bad, on_redirect=good)

    def random_load(self, F, tries=0):
        """Sorteia faixa de estrelas, ordenacao e pagina e embaralha: feed aleatorio, sem lista fixa."""
        if self.rbusy or time.time() < self.rwait:
            return
        self.rbusy = True
        lo, hi = random.choice(BANDS)
        qs = "stars:%d..%d" % (lo, hi) + ("" if F == "Todos" else " language:" + F)
        url = "https://api.github.com/search/repositories?" + urlencode(dict(
            q=qs, sort=random.choice(["stars", "updated", "forks"]), order="desc",
            per_page=100, page=random.randint(1, 10)))

        def good(req, res):
            self.rbusy = False
            items = map_items(res.get("items", [])) if isinstance(res, dict) else []
            if not items and tries < 5:
                return self.random_load(F, tries + 1)
            random.shuffle(items)
            had = len(self.view())
            have = {x["n"] for x in self.all}
            self.all += [x for x in items if x["n"] not in have]
            self.status = "ok"
            if had == 0 or self.card is None or self.empty:
                self.show(0)
            if items and len(self.view()) - self.idx < 100:
                Clock.schedule_once(lambda dt: self.load_more(), 0.5)

        def bad(req, err):
            self.rbusy = False
            if getattr(req, "resp_status", None) == 422 and tries < 5:
                return self.random_load(F, tries + 1)
            self.rwait, self.status = time.time() + 30, "err"
            if not self.view():
                self.show(0)

        UrlRequest(url, req_headers=self.app.headers(), on_success=good, on_failure=bad, on_error=bad)

    def retry(self):
        self.status, self.rwait = "loading", 0
        self.show(0)
        self.load_more()

    def load_more(self):
        if self.filter == "Para voce" and not self.q:
            return self.load_fy()
        F = "Todos" if self.filter == "Novos" else self.filter
        if not self.q:
            if F in ("Salvos", "Outro"):
                return
            return self.random_load(F)
        key = "q:" + self.q if self.q else F
        if self.q:
            b = "topic:" + self.q
        elif F == "Todos":
            b = "stars:>500"
        elif F in ("Salvos", "Outro"):
            return
        else:
            b = "language:" + F
        s = self.src.setdefault(key, dict(page=0, max=None, done=False, busy=False, wait=0))
        if s["busy"] or s["done"] or time.time() < s["wait"]:
            return
        flt = self.filter

        def ok(items):
            first = not s.get("seen")
            s["seen"] = 1
            if not self.q and key == "Todos" and first:
                self.all = items
            else:
                have = {x["n"] for x in self.all}
                self.all += [x for x in items if x["n"] not in have]
            if (self.filter == flt or self.q) and (first or self.card is None):
                self.show(0)
            if not s["done"] and len(self.view()) - self.idx < 100:
                self.load_more()

        def fail():
            s["wait"] = time.time() + 30

        self.fetch_page(b, s, ok, fail)

    def load_fy(self):
        """'Para voce': busca no GitHub usando as linguagens e palavras que o usuario mais curte."""
        P = self.app.P
        ls, ks = top_k(P["wl"], 3), top_k(P["wk"], 4)
        qs = ["language:" + l for l in ls] + [k + " in:name,description" for k in ks]
        qs += ["language:%s %s in:name,description" % (l, k) for l in ls[:2] for k in ks[:2]]
        qs = qs or ["stars:>500"]
        for t in range(len(qs)):
            bq = qs[(self.fy_i + t) % len(qs)]
            s = self.src.setdefault("fy:" + bq, dict(page=0, max=None, done=False, busy=False, wait=0))
            if s["busy"] or s["done"] or time.time() < s["wait"]:
                continue
            self.fy_i += t + 1

            def ok(items, s=s):
                have = {x["n"] for x in self.all}
                hf = {x["n"] for x in self.fy}
                for x in items:
                    if x["n"] not in have:
                        self.all.append(x)
                        have.add(x["n"])
                self.fy += rank(self.app.P, [x for x in items if x["n"] not in hf])
                if self.filter == "Para voce" and self.card is None:
                    self.show(0)
                if not s["done"] and len(self.fy) - self.idx < 100:
                    self.load_fy()

            def fail(s=s):
                s["wait"] = time.time() + 30

            self.fetch_page(bq, s, ok, fail)
            return

    # ---- visto / atencao ----
    def track(self, repo):
        self._leave()
        self._cur, self._t0 = repo, time.time()
        self._ev = Clock.schedule_once(lambda dt: self._seen(repo), 1.5)

    def _seen(self, r):
        P = self.app.P
        if r["n"] not in P["seen"]:
            P["seen"][r["n"]] = int(time.time())
            self.app.save_profile()
        if self.card and self.card.repo["n"] == r["n"]:
            self.card.badge.text = "Visto"

    def _leave(self):
        r = self._cur
        if not r:
            return
        if self._ev:
            self._ev.cancel()
        dt = time.time() - self._t0
        if dt >= 4:
            learn(self.app.P, r, 1)
        elif dt < 0.8:
            learn(self.app.P, r, -0.2)
        self.app.save_profile()
        self._cur = None

    # ---- tela ----
    def _resize(self, *_):
        if self.card:
            self.card.size, self.card.pos = self.size, self.pos

    def show(self, direction=0, keep=False):
        v = self.view()
        if self.card:
            self.remove_widget(self.card)
            self.card = None
        if self.empty:
            self.remove_widget(self.empty)
            self.empty = None
        if not v:
            self._leave()
            box = BoxLayout(orientation="vertical", size_hint=(None, None), size=(dp(290), dp(150)),
                            spacing=dp(10), pos_hint={"center_x": 0.5, "center_y": 0.5})
            if self.filter == "Salvos":
                txt = "Nada salvo ainda.\nToque duas vezes em um repositorio."
            elif self.status == "err":
                txt = "Nao consegui falar com o GitHub.\nConfira a conexao ou o token."
            elif self.status == "loading":
                txt = "Carregando repositorios..."
            else:
                txt = "Nada por aqui."
            lb = Label(text=txt, halign="center", font_size=sp(17), color=(1, 1, 1, 0.9))
            if self.status == "loading" and self.filter != "Salvos":
                a = Animation(opacity=0.35, d=0.8) + Animation(opacity=1, d=0.8)
                a.repeat = True
                a.start(lb)
            box.add_widget(lb)
            if self.status == "err" and self.filter != "Salvos":
                b = RBtn("Tentar de novo", (1, 1, 1, 0.95), hexc("#111111"), size_hint_y=None, height=dp(46))
                b.bind(on_release=lambda *_: self.retry())
                box.add_widget(b)
            self.empty = box
            self.add_widget(box)
            return
        self.idx = max(0, min(self.idx, len(v) - 1))
        new = Card(v[self.idx], self)
        new.size = self.size
        new.pos = self.pos
        self.add_widget(new, index=len(self.children))
        self.card = new
        self.track(v[self.idx])

    def go(self, step):
        v = self.view()
        j = self.idx + step
        if not v or j < 0 or j >= len(v):
            return
        old = self.card
        self.idx = j
        new = Card(v[j], self)
        new.size = self.size
        h = self.height
        new.pos = (self.x, self.y - h if step > 0 else self.y + h)
        self.add_widget(new)
        self.card = new
        self.track(v[j])
        Animation(y=self.y, d=0.22, t="out_cubic").start(new)
        if old:
            a = Animation(y=self.y + h if step > 0 else self.y - h, d=0.22, t="out_cubic")
            a.bind(on_complete=lambda *_: self.remove_widget(old))
            a.start(old)
        if self.idx >= len(v) - 100:  # mantem sempre ~100 repositorios carregados a frente
            self.load_more()

    # ---- gestos ----
    def on_touch_down(self, touch):
        if super().on_touch_down(touch):
            return True
        if self.collide_point(*touch.pos):
            touch.ud["feed"] = touch.pos
            if touch.is_double_tap and self.card:
                r = self.card.repo
                if not self.is_saved(r):
                    self.toggle_save(r)
            return True
        return False

    def on_touch_up(self, touch):
        handled = super().on_touch_up(touch)
        start = touch.ud.get("feed")
        if start:
            dy, dx = touch.y - start[1], touch.x - start[0]
            if abs(dy) > dp(60) and abs(dy) > abs(dx):
                self.go(1 if dy > 0 else -1)
            return True
        return handled


class GitShortsApp(App):
    title = "GitShorts"

    def build(self):
        Window.clearcolor = hexc("#141414")
        Window.softinput_mode = "below_target"
        self.store = JsonStore(os.path.join(self.user_data_dir, "gitshorts.json"))
        self.token = self.store.get("cfg")["token"] if self.store.exists("cfg") else ""
        self.acc = dict(self.store.get("acc")) if self.store.exists("acc") else {"active": None, "list": []}
        key = "p_" + str(self.acc.get("active"))
        if self.acc.get("active") and self.store.exists(key):
            self.P = dict(self.store.get(key))
        else:
            self.new_profile("")
            if self.store.exists("saved"):  # migra salvos da versao anterior
                self.P["saved"] = dict(self.store.get("saved")["items"])
                self.save_profile()
        root = FloatLayout()
        self.feed = Feed(self)
        root.add_widget(self.feed)
        root.add_widget(Fade())

        top = BoxLayout(orientation="vertical", size_hint=(1, None), height=dp(100),
                        pos_hint={"top": 1}, padding=(dp(10), dp(8), dp(10), dp(6)), spacing=dp(8))
        self.bar1 = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))      # busca + conta/token
        bar = ScrollView(size_hint=(1, None), height=dp(34), do_scroll_y=False, bar_width=0)
        self.chips = BoxLayout(size_hint=(None, 1), spacing=dp(8))                 # filtros rapidos
        self.chips.bind(minimum_width=self.chips.setter("width"))
        bar.add_widget(self.chips)
        top.add_widget(self.bar1)
        top.add_widget(bar)
        root.add_widget(top)
        self.build_chips()
        self.feed.show(0)
        self.feed.load_more()
        return root

    # ---- contas locais ----
    def save_profile(self):
        self.store.put("p_" + self.P["code"], **self.P)
        self.store.put("acc", active=self.P["code"], list=self.acc["list"])

    def activate(self, p):
        self.P = p
        if not any(a["code"] == p["code"] for a in self.acc["list"]):
            self.acc["list"].append({"code": p["code"], "email": p.get("email", "")})
        self.save_profile()

    def new_profile(self, email=""):
        self.activate(dict(code=gen_code(), email=email.strip().lower(), created=int(time.time()),
                           seen={}, saved={}, wl={}, wk={}))

    def ask_account(self):
        P = self.P
        sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12),
                        padding=(dp(4), dp(2), dp(4), dp(10)))
        box.bind(minimum_height=box.setter("height"))
        sv.add_widget(box)
        p = self.popup("", sv, 0.92)
        flag = {"del": False}

        def done(msg):
            p.dismiss()
            self.feed.reset()
            self.build_chips()
            self.toast(msg)

        def login():
            v = ti.input.text.strip()
            m = [a for a in self.acc["list"] if a["code"] == v.upper() or (
                "@" in v and a.get("email") == v.lower())]
            k = "p_" + m[0]["code"] if m else ""
            if m and self.store.exists(k):
                self.save_profile()
                self.activate(dict(self.store.get(k)))
                done("Conta carregada.")
            else:
                self.toast("Nao encontrei neste aparelho. Use importar backup.")

        def new():
            self.save_profile()
            t = ti.input.text
            self.new_profile(t if "@" in t else "")
            done("Conta criada: " + self.P["code"])

        def imp():
            try:
                q = json.loads(base64.b64decode(ba.input.text.strip()).decode("utf-8"))
                if "code" not in q or "seen" not in q:
                    raise ValueError
                self.save_profile()
                self.activate(q)
                done("Backup importado.")
            except Exception:
                self.toast("Backup invalido.")

        def out():
            self.save_profile()
            self.new_profile("")
            done("Voce saiu. Perfil novo criado.")

        def delete():
            if not flag["del"]:
                flag["del"] = True
                dbtn.text = "Toque de novo para apagar"
                Clock.schedule_once(lambda dt: (flag.__setitem__("del", False),
                                                setattr(dbtn, "text", "Apagar esta conta")), 4)
                return
            code = self.P["code"]
            if self.store.exists("p_" + code):
                self.store.delete("p_" + code)
            self.acc["list"] = [a for a in self.acc["list"] if a["code"] != code]
            self.new_profile("")
            done("Conta apagada.")

        # cabecalho: avatar + codigo + email
        head = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(12))
        color = hexc(list(LANG.values())[sum(map(ord, P["code"])) % (len(LANG) - 1)][0])
        head.add_widget(Avatar(P["code"][3:5], color))
        info = mk("[size=12sp][color=9a9aa5]Sua conta[/color][/size]\n[b][size=19sp]%s[/size][/b]\n"
                  "[size=12sp][color=9a9aa5]%s[/color][/size]" % (P["code"], P.get("email") or "sem e-mail"),
                  14, h=62)
        head.add_widget(info)
        cp = btn("Copiar", "glass", lambda: (Clipboard.copy(P["code"]), self.toast("Codigo copiado.")),
                 h=34, size_hint_x=None, width=dp(72))
        cp.pos_hint = {"center_y": 0.5}
        head.add_widget(cp)
        box.add_widget(head)

        # numeros
        stats = BoxLayout(size_hint_y=None, height=dp(66), spacing=dp(8))
        stats.add_widget(Stat(len(P["seen"]), "vistos"))
        stats.add_widget(Stat(len(P["saved"]), "salvos"))
        stats.add_widget(Stat(len(P["wk"]) + len(P["wl"]), "gostos"))
        box.add_widget(stats)

        # gostos aprendidos
        box.add_widget(section("O que voce curte"))
        likes = StackLayout(orientation="lr-tb", spacing=(dp(6), dp(6)), size_hint_y=None)
        likes.bind(minimum_height=likes.setter("height"))
        for k in (top_k(P["wl"], 3) + top_k(P["wk"], 5)) or ["ainda aprendendo..."]:
            likes.add_widget(Pill(k, (1, 1, 1, 0.14), WHITE))
        box.add_widget(likes)

        # entrar / criar
        box.add_widget(section("Entrar ou criar conta"))
        ti = Field(hint="Codigo GS-... ou e-mail")
        box.add_widget(ti)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(btn("Entrar", "primary", login))
        row.add_widget(btn("Criar nova", "glass", new))
        box.add_widget(row)

        # backup
        box.add_widget(section("Backup (levar para outro aparelho)"))
        ba = Field(hint="Cole aqui o backup para importar", multiline=True, height=72)
        box.add_widget(ba)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(btn("Copiar backup", "glass", lambda: (Clipboard.copy(base64.b64encode(
            json.dumps(self.P).encode("utf-8")).decode()), self.toast("Backup copiado."))))
        row.add_widget(btn("Importar", "glass", imp))
        box.add_widget(row)
        box.add_widget(mk("Sem servidor: o codigo e o e-mail identificam contas guardadas neste aparelho "
                          "(o e-mail nao e verificado). Para outro aparelho, use o backup.", 12,
                          (1, 1, 1, 0.5)))

        # sair / apagar
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        row.add_widget(btn("Sair", "glass", out))
        dbtn = btn("Apagar esta conta", "danger", delete)
        row.add_widget(dbtn)
        box.add_widget(row)

    def do_search(self, w):
        t = w.text.strip()
        if t:
            self.feed.search(t)
        elif self.feed.q:
            self.feed.clear_search()
        self.build_chips()

    def build_chips(self):
        q = self.feed.q
        dark, glass = hexc("#111111"), (0, 0, 0, 0.42)
        # linha 1: aba de busca (separada) + conta/token
        self.bar1.clear_widgets()
        sb = SearchBox(q)
        sb.input.bind(on_text_validate=self.do_search)
        self.bar1.add_widget(sb)
        if q:
            x = RBtn("Limpar", (1, 1, 1, 0.95), dark, size_hint=(None, 1), width=dp(72), font_size=sp(13))
            x.bind(on_release=lambda *_: self.chip("Limpar"))
            self.bar1.add_widget(x)
        for name in ("Conta", "Token"):
            b = RBtn(name, glass, WHITE, size_hint=(None, 1), width=dp(66), font_size=sp(13))
            b.bind(on_release=lambda w, n=name: self.chip(n))
            self.bar1.add_widget(b)
        # linha 2: filtros rapidos por linguagem/tipo
        self.chips.clear_widgets()
        for name in FILTERS:
            on = name == self.feed.filter
            b = RBtn({"Todos": "Aleatorio"}.get(name, name), (1, 1, 1, 0.95) if on else glass,
                     dark if on else WHITE, size_hint=(None, None), height=dp(34))
            b.font_size = sp(13)
            b.bind(texture_size=lambda w, sz: setattr(w, "width", sz[0] + dp(26)))
            b.bind(on_release=lambda w, n=name: self.chip(n))
            self.chips.add_widget(b)

    def chip(self, name):
        if name == "Conta":
            return self.ask_account()
        if name == "Token":
            return self.ask_token()
        if name == "Limpar":
            self.feed.clear_search()
        else:
            self.feed.set_filter(name)
        self.build_chips()

    def headers(self):
        h = {"Accept": "application/vnd.github+json", "User-Agent": "GitShorts"}
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        return h

    # ---- popups ----
    def popup(self, title, content, h=0.5):
        p = Popup(title=title, content=content, size_hint=(0.92, h), background="",
                  background_color=(0.09, 0.09, 0.11, 0.98), separator_color=hexc("#8a5cf6"),
                  title_size=sp(17), separator_height=dp(2) if title else 0)
        p.open()
        return p

    def toast(self, msg):
        t = Pill(msg, (1, 1, 1, 0.96), hexc("#111111"), text_size=(Window.width * 0.8, None),
                 halign="center", pos_hint={"center_x": 0.5, "y": 0.06})
        self.root.add_widget(t)
        a = Animation(opacity=0, d=0.5)
        a.bind(on_complete=lambda *_: self.root.remove_widget(t))
        Clock.schedule_once(lambda dt: a.start(t), 2.6)

    def ask_token(self):
        tok = self.token
        sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12),
                        padding=(dp(4), dp(2), dp(4), dp(10)))
        box.bind(minimum_height=box.setter("height"))
        sv.add_widget(box)
        p = self.popup("", sv, 0.82)

        head = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(10))
        head.add_widget(mk("[b][size=20sp]Token do GitHub[/size][/b]", 14, h=34))
        head.add_widget(Pill("Ativo" if tok else "Sem token", GREEN if tok else (1, 1, 1, 0.14), WHITE,
                             pos_hint={"center_y": 0.5}))
        box.add_widget(head)
        if tok:
            masked = (tok[:11] + "..." + tok[-4:]) if len(tok) > 18 else "salvo"
            box.add_widget(mk("Salvo neste aparelho: [b]%s[/b]" % masked, 13, (1, 1, 1, 0.6)))
        box.add_widget(mk("Opcional. Com token, o limite da API do GitHub sobe de 60 para 5.000 "
                          "requisicoes por hora e as buscas ficam bem mais rapidas.", 14, (1, 1, 1, 0.8)))

        box.add_widget(section("Cole seu token"))
        fld = Field(text=tok, hint="github_pat_...", password=True)
        box.add_widget(fld)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        show = btn("Mostrar", "glass", h=40)

        def toggle():
            fld.input.password = not fld.input.password
            show.text = "Mostrar" if fld.input.password else "Ocultar"

        show.bind(on_release=lambda *_: toggle())
        row.add_widget(show)
        row.add_widget(btn("Colar", "glass", lambda: setattr(fld.input, "text", Clipboard.paste() or ""), h=40))
        box.add_widget(row)

        res = mk("", 13, (1, 1, 1, 0.8))
        box.add_widget(res)

        def save(value):
            self.token = value.strip()
            self.store.put("cfg", token=self.token)
            p.dismiss()
            self.feed.src.clear()
            self.feed.load_more()
            self.toast("Token salvo." if self.token else "Token removido.")

        def test():
            v = fld.input.text.strip()
            h = dict(self.headers())
            h.pop("Authorization", None)
            if v:
                h["Authorization"] = "Bearer " + v
            res.color, res.text = (1, 1, 1, 0.7), "Testando..."

            def good(req, r):
                c, sr = r["resources"]["core"], r["resources"]["search"]
                res.color = (0.45, 0.9, 0.6, 1)
                res.text = "%s\nBuscas por minuto: %d\nRequisicoes por hora: %d (restam %d)" % (
                    "Token valido." if v else "Sem token.", sr["limit"], c["limit"], c["remaining"])

            def bad(req, err):
                res.color = (1, 0.55, 0.55, 1)
                res.text = "Token invalido ou sem conexao com o GitHub."

            UrlRequest("https://api.github.com/rate_limit", req_headers=h, on_success=good,
                       on_failure=bad, on_error=bad)

        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        row.add_widget(btn("Salvar", "primary", lambda: save(fld.input.text), h=46))
        row.add_widget(btn("Testar", "glass", test, h=46))
        box.add_widget(row)
        if tok:
            box.add_widget(btn("Remover token", "danger", lambda: save("")))

        box.add_widget(section("Como criar"))
        box.add_widget(mk("1. Abra o GitHub e va em Settings > Developer settings.\n"
                          "2. Fine-grained tokens > Generate new token.\n"
                          "3. Repository access: Public repositories (read-only).\n"
                          "4. Nao marque nenhuma permissao extra e gere o token.", 13, (1, 1, 1, 0.65)))
        box.add_widget(btn("Criar token no GitHub", "glass",
                           lambda: open_url("https://github.com/settings/personal-access-tokens/new")))

    def show_readme(self, repo):
        learn(self.P, repo, 2)
        self.save_profile()
        sv = ScrollView()
        body = Label(text="Carregando README...", size_hint_y=None, halign="left", valign="top",
                     font_size=sp(14))
        body.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        body.bind(texture_size=lambda w, s: setattr(w, "height", s[1]))
        sv.add_widget(body)
        self.popup(repo["n"], sv, 0.85)
        h = self.headers()
        h["Accept"] = "application/vnd.github.raw"

        def good(req, res):
            t = res.decode("utf-8", "ignore") if isinstance(res, bytes) else str(res)
            t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
            t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
            t = re.sub(r"<[^>]+>", "", t)
            body.text = t[:8000].replace("[", "(").replace("]", ")")

        def bad(req, err):
            body.text = (repo.get("d") or "") + "\n\nNao foi possivel carregar o README. Use 'Abrir'."

        UrlRequest("https://api.github.com/repos/%s/readme" % repo["n"], req_headers=h,
                   on_success=good, on_failure=bad, on_error=bad)


if __name__ == "__main__":
    GitShortsApp().run()
