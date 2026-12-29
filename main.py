import os, re, ssl, threading, urllib.request
from urllib.parse import urlparse, unquote
import certifi
import flet as ft
import yt_dlp

AMBER, BG, CARD, FIELD = "#ffb02e", "#12150f", "#20251b", "#171b13"
CORAL, MINT, SKY, VIOLET = "#ff6b57", "#3ddc97", "#4cc9f0", "#b388ff"
FORMATS = {"Vidéo, meilleure qualité": "best[vcodec!=none][acodec!=none]/best",
           "Vidéo 720p": "best[height<=720]/best", "Vidéo 480p": "best[height<=480]/best",
           "Musique": "bestaudio[ext=m4a]/bestaudio/best"}
CTX = ssl.create_default_context(cafile=certifi.where())

class Stop(Exception):
    pass

def folder():
    android = "/storage/emulated/0/Download"
    base = android if os.path.isdir(android) else os.path.join(os.path.expanduser("~"), "Downloads")
    home = os.path.expanduser("~")
    if "/Containers/Data/Application/" in home:  # iPhone et iPad
        base = os.path.join(home, "Documents")
    for d in (os.path.join(base, "StyveDownloadPro"), os.path.join(os.getenv("FLET_APP_STORAGE_DATA", "."), "downloads")):
        try:
            os.makedirs(d, exist_ok=True)
            test = os.path.join(d, ".test")
            open(test, "w").close()
            os.remove(test)
            return d
        except OSError:
            pass
    raise OSError("Aucun dossier accessible en écriture")

def free_path(d, name):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(". ")[-150:] or "fichier"
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(d, name), 1
    while os.path.exists(path) or os.path.exists(path + ".part"):
        path, n = os.path.join(d, f"{stem} ({n}){ext}"), n + 1
    return path

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        r = urllib.request.urlopen(req, timeout=30, context=CTX)
    except urllib.error.HTTPError:
        return None
    if "text/html" in r.headers.get("Content-Type", ""):
        r.close()
        return None
    return r

def file_name(r):
    return r.headers.get_filename() or unquote(os.path.basename(urlparse(r.url).path))

def analyze(url, fmt):
    r = fetch(url)
    if r:
        with r:
            return {"title": file_name(r), "size": int(r.headers.get("Content-Length") or 0), "site": "Fichier direct"}
    with yt_dlp.YoutubeDL({"format": fmt, "noplaylist": True, "quiet": True, "no_warnings": True}) as y:
        i = y.extract_info(url, download=False)
    parts = i.get("requested_formats") or [i]
    size = sum(p.get("filesize") or p.get("filesize_approx") or (p.get("tbr") or 0) * 125 * (i.get("duration") or 0) for p in parts)
    return {"title": i.get("title"), "size": size, "site": i.get("extractor_key"), "thumb": i.get("thumbnail"),
            "who": i.get("uploader"), "duration": i.get("duration_string"), "views": i.get("view_count")}

def download(url, fmt, d, progress, stop):
    r = fetch(url)
    if r:
        with r:
            name = file_name(r)
            path, total, done = free_path(d, name), int(r.headers.get("Content-Length") or 0), 0
            try:
                with open(path + ".part", "wb") as f:
                    while chunk := r.read(262144):
                        if stop.is_set():
                            raise Stop()
                        f.write(chunk)
                        done += len(chunk)
                        progress(done, total)
                if total and done < total:
                    raise OSError("Téléchargement incomplet")
                os.replace(path + ".part", path)
            finally:
                if os.path.exists(path + ".part"):
                    os.remove(path + ".part")
        return path

    def hook(s):
        if stop.is_set():
            raise Stop()
        progress(s.get("downloaded_bytes", 0), s.get("total_bytes") or s.get("total_bytes_estimate") or 0)

    opts = {"format": fmt,
            "outtmpl": os.path.join(d, "%(title).100s [%(id)s].%(ext)s"), "noplaylist": True,
            "progress_hooks": [hook], "quiet": True, "no_warnings": True, "noprogress": True}
    with yt_dlp.YoutubeDL(opts) as y:
        return y.prepare_filename(y.extract_info(url))

def title(text, color, icon):
    return ft.Row([ft.Container(ft.Icon(icon, color=BG, size=20), bgcolor=color, padding=7, border_radius=10),
                   ft.Text(text, font_family="Stencil", size=24, color=color, expand=True)], spacing=10)

def card(*controls, accent="#343b2b", **kw):
    return ft.Container(ft.Column(list(controls), spacing=12), bgcolor=CARD, padding=18, border_radius=20,
                        border=ft.border.only(top=ft.BorderSide(3, accent)),
                        shadow=ft.BoxShadow(blur_radius=18, color="#66000000", offset=ft.Offset(0, 6)), **kw)

def button(text, on_click, color="#363e2c", fg="white", **kw):
    return ft.FilledButton(text, on_click=on_click, height=48, style=ft.ButtonStyle(
        bgcolor={"disabled": "#2a2f22", "": color}, color={"disabled": "#7d8570", "": fg},
        shape=ft.RoundedRectangleBorder(radius=14)), **kw)

def main(page: ft.Page):
    page.title, page.bgcolor, page.padding = "StyveDownloadPro", BG, 16
    page.theme_mode, page.scroll = ft.ThemeMode.DARK, ft.ScrollMode.AUTO
    page.fonts = {"Stencil": "stencil.ttf"}
    page.theme = ft.Theme(color_scheme_seed=AMBER)
    desktop = os.name == "nt"
    stop, seen = threading.Event(), [""]

    link = ft.TextField(hint_text="https://…", bgcolor=FIELD, filled=True, border_radius=8, expand=True)
    fmt = ft.Dropdown(label="Format", value=next(iter(FORMATS)), expand=True,
                      options=[ft.dropdown.Option(k) for k in FORMATS])
    dest = ft.TextField(label="Dossier de destination", value=folder(), read_only=True, expand=True, bgcolor=FIELD, filled=True)
    preview = card(accent=MINT, visible=False, opacity=0, animate_opacity=350)
    status = ft.Text("Prêt à télécharger", color=MINT, weight=ft.FontWeight.BOLD)
    bar = ft.ProgressBar(value=0, color=MINT, bgcolor=FIELD, bar_height=12, border_radius=6)
    detail = ft.Text(size=12, color="#b9c0a8")
    history = ft.Column([ft.Text("Aucun fichier pour le moment.", color="#b9c0a8")], spacing=8)
    count = ft.Text("0 fichier", size=12, color="#b9c0a8")

    def busy(on):
        analyze_b.disabled = download_b.disabled = on
        stop_b.disabled = True

    def valid():
        url = (link.value or "").strip()
        ok = urlparse(url).scheme in ("http", "https")
        link.error_text = None if ok else "Entrez un lien qui commence par http:// ou https://"
        page.update()
        return url if ok else None

    def explain(ex):
        if "410" in str(ex) or "404" in str(ex):
            return "Cette page n’existe plus ou le site la refuse. Ouvrez le lien dans votre navigateur pour vérifier."
        return str(ex)[:250]

    def show(i):
        size = f"Taille estimée : {i['size'] / 1048576:.1f} Mo" if i.get("size") else "Taille inconnue"
        tags = [size, i.get("site"), i.get("duration"), f"{i['views']:,} vues".replace(",", " ") if i.get("views") else None]
        chips = ft.Row([ft.Container(ft.Text(t, size=12, weight=ft.FontWeight.BOLD), bgcolor="#3a3056", padding=8,
                                     border_radius=10) for t in tags if t], wrap=True)
        info = ft.Column([ft.Text(i.get("title") or "Sans titre", size=16, weight=ft.FontWeight.BOLD),
                          ft.Text(i.get("who") or "", color="#b9c0a8"), chips], width=440)
        image = [ft.Image(src=i["thumb"], width=220, height=124, fit=ft.ImageFit.COVER, border_radius=8)] if i.get("thumb") else []
        preview.content.controls = [ft.Row(image + [info], wrap=True, spacing=16)]
        preview.visible = True
        page.update()
        preview.opacity = 1

    def run(job):
        busy(True)
        page.update()

        def work():
            try:
                job()
            except Exception as ex:
                status.value = "Arrêté" if stop.is_set() else "Échec"
                detail.value = "" if stop.is_set() else explain(ex)
                bar.value = 0
            busy(False)
            page.update()

        page.run_thread(work)

    def inspect(e=None):
        url = valid()
        if not url or analyze_b.disabled:
            return
        preview.visible, preview.opacity = False, 0
        status.value, detail.value, bar.value = "Analyse en cours…", "", None

        def job():
            show(analyze(url, FORMATS[fmt.value]))
            status.value, bar.value = "Prêt à télécharger", 0

        run(job)

    def start(e=None):
        url = valid()
        if not url or download_b.disabled:
            return
        stop.clear()
        status.value, detail.value, bar.value = "Préparation…", "", None
        choice, where, last = FORMATS[fmt.value], dest.value, [-1]

        def progress(done, total):
            step = int(done * 100 / total) if total else done // 1048576
            if step != last[0]:
                last[0] = step
                bar.value = min(done / total, 1) if total else None
                status.value = f"Téléchargement : {step} %" if total else f"Téléchargement : {step} Mo"
                page.update()

        def job():
            path = download(url, choice, where, progress, stop)
            status.value, detail.value, bar.value = "Téléchargement terminé", path, 1
            if count.data is None:
                history.controls.clear()
            count.data = (count.data or 0) + 1
            count.value = f"{count.data} fichier(s)"
            open_it = [ft.TextButton("Ouvrir", on_click=lambda _: os.startfile(path))] if desktop else []
            history.controls.insert(0, ft.Container(ft.Row([ft.Text(os.path.basename(path), expand=True, max_lines=2)] + open_it),
                                                    bgcolor=FIELD, padding=12, border_radius=8))

        run(job)
        stop_b.disabled = False
        page.update()

    def clip():
        found = re.search(r"https?://\S+", page.get_clipboard() or "")
        return found.group(0) if found else ""

    def paste(e=None):
        link.value = clip() or link.value
        inspect()

    def detect():
        url = clip()
        if url and url != seen[0] and not analyze_b.disabled:
            seen[0] = link.value = url
            inspect()

    def clear(e):
        link.value, preview.visible = "", False
        page.update()

    def picked(e):
        if e.path:
            dest.value = e.path
            page.update()

    picker = ft.FilePicker(on_result=picked)
    page.overlay.append(picker)
    analyze_b = button("Analyser", inspect, AMBER, BG, icon=ft.Icons.SEARCH)
    download_b = button("TÉLÉCHARGER MAINTENANT", start, AMBER, BG, icon=ft.Icons.BOLT, expand=True)
    stop_b = button("Arrêter", lambda _: stop.set(), CORAL, BG, disabled=True)
    link.on_submit = inspect

    sites = [("YouTube", "#ff5c5c"), ("Facebook", "#6ea8ff"), ("Instagram", "#ff7ab6"), ("TikTok", SKY),
             ("Twitch", VIOLET), ("Reddit", "#ff9f45"), ("Autres sites", MINT)]
    page.add(ft.SafeArea(ft.Column([
        ft.Container(ft.Column([ft.Text("StyveDownloadPro", font_family="Stencil", size=46, color=BG),
                               ft.Text("Vidéos, musique et fichiers. Analysez le lien avant de télécharger.", color=BG)], spacing=2),
                     gradient=ft.LinearGradient([AMBER, CORAL], begin=ft.alignment.top_left, end=ft.alignment.bottom_right),
                     padding=22, border_radius=20),
        ft.Row([ft.Container(ft.Text(n, color=BG, weight=ft.FontWeight.BOLD), bgcolor=c, padding=ft.padding.symmetric(8, 16),
                             border_radius=20) for n, c in sites], wrap=True),
        card(title("Votre lien", AMBER, ft.Icons.LINK), ft.Row([link]),
             ft.Row([button("Effacer", clear), button("Coller", paste, SKY, BG), analyze_b], wrap=True), accent=AMBER),
        preview,
        card(title("Format et dossier", VIOLET, ft.Icons.TUNE), ft.Row([fmt]),
             ft.Row([dest] + ([button("Parcourir…", lambda _: picker.get_directory_path())] if desktop else [])), accent=VIOLET),
        card(title("Progression", MINT, ft.Icons.SPEED), status, bar, detail, accent=MINT),
        ft.Row([download_b, stop_b] + ([button("Dossier", lambda _: os.startfile(dest.value))] if desktop else [])),
        card(title("Historique", SKY, ft.Icons.HISTORY), count, history, accent=SKY),
    ], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)))
    page.on_app_lifecycle_state_change = lambda e: detect() if e.state == ft.AppLifecycleState.RESUME else None
    page.window.on_event = lambda e: detect() if e.type == ft.WindowEventType.FOCUS else None
    detect()

if __name__ == "__main__":
    ft.app(main, assets_dir="assets")
