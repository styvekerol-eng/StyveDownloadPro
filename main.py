import os, re, ssl, threading, urllib.request
from urllib.parse import urlparse, unquote
import certifi
import flet as ft
import yt_dlp

AMBER, BG, CARD = "#ffb02e", "#171a14", "#23271e"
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

def download(url, audio, progress, stop):
    d = folder()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        r = urllib.request.urlopen(req, timeout=30, context=CTX)
    except urllib.error.HTTPError:
        r = None  # certains sites refusent : yt-dlp essaie
    if r and "text/html" not in r.headers.get("Content-Type", ""):
        with r:
            name = r.headers.get_filename() or unquote(os.path.basename(urlparse(r.url).path))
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
    if r:
        r.close()

    def hook(s):
        if stop.is_set():
            raise Stop()
        progress(s.get("downloaded_bytes", 0), s.get("total_bytes") or s.get("total_bytes_estimate") or 0)

    opts = {"format": "bestaudio[ext=m4a]/bestaudio/best" if audio else "best[vcodec!=none][acodec!=none]/best",
            "outtmpl": os.path.join(d, "%(title).100s [%(id)s].%(ext)s"), "noplaylist": True,
            "progress_hooks": [hook], "quiet": True, "no_warnings": True, "noprogress": True}
    with yt_dlp.YoutubeDL(opts) as y:
        return y.prepare_filename(y.extract_info(url))

def main(page: ft.Page):
    page.title, page.bgcolor, page.padding = "StyveDownloadPro", BG, 20
    page.theme_mode, page.scroll = ft.ThemeMode.DARK, ft.ScrollMode.AUTO
    page.fonts = {"Stencil": "stencil.ttf"}
    page.theme = ft.Theme(color_scheme_seed=AMBER)
    link = ft.TextField(label="Collez le lien ici", border_radius=12)
    audio = ft.Switch(label="Musique seulement")
    items = ft.Column(spacing=10)

    def start(e):
        url = (link.value or "").strip()
        if urlparse(url).scheme not in ("http", "https"):
            link.error_text = "Entrez un lien qui commence par http:// ou https://"
            return page.update()
        link.error_text, link.helper_text, link.value = None, None, ""
        stop, only_audio = threading.Event(), audio.value
        bar = ft.ProgressBar(value=None, color=AMBER, bar_height=8)
        status = ft.Text("Préparation…")
        cancel = ft.TextButton("Annuler", on_click=lambda _: stop.set())
        card = ft.Container(ft.Column([ft.Text(url, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), bar,
                            ft.Row([ft.Container(status, expand=True), cancel])]),
                            bgcolor=CARD, padding=14, border_radius=14, opacity=0, animate_opacity=350)
        items.controls.insert(0, card)
        page.update()
        card.opacity = 1
        page.update()
        last = [-1]

        def progress(done, total):
            step = int(done * 100 / total) if total else done // 1048576
            if step != last[0]:
                last[0] = step
                bar.value = min(done / total, 1) if total else None
                status.value = f"{step} %" if total else f"{step} Mo"
                page.update()

        def work():
            try:
                path = download(url, only_audio, progress, stop)
                bar.value, status.value = 1, f"Terminé : {path}"
            except Exception as ex:
                bar.value = 0
                status.value = "Annulé" if stop.is_set() else f"Échec : {str(ex)[:200]}"
            cancel.visible = False
            page.update()

        page.run_thread(work)

    def press(e):
        button.scale = 0.96 if e.data == "true" else 1
        button.update()

    button = ft.Container(ft.Text("Télécharger", color=BG, size=18, weight=ft.FontWeight.BOLD),
                          bgcolor=AMBER, padding=16, border_radius=12, alignment=ft.alignment.center,
                          on_click=start, on_hover=press, animate_scale=120)
    link.on_submit = start
    seen = [""]

    def clip():
        text = (page.get_clipboard() or "").strip()
        found = re.search(r"https?://\S+", text)
        return found.group(0) if found else ""

    def detect():
        url = clip()
        if url and url != seen[0]:
            seen[0] = link.value = url
            link.helper_text = "Lien copié détecté. Appuyez sur Télécharger."
            page.update()

    def paste(e):
        link.value = clip() or link.value
        start(e)

    page.on_app_lifecycle_state_change = lambda e: detect() if e.state == ft.AppLifecycleState.RESUME else None
    page.window.on_event = lambda e: detect() if e.type == ft.WindowEventType.FOCUS else None
    paste_button = ft.OutlinedButton("Coller et télécharger", on_click=paste)
    page.add(ft.SafeArea(ft.Column([
        ft.Text("StyveDownloadPro", font_family="Stencil", size=40, color=AMBER),
        ft.Text("Vidéos, musique, ISO, RAR, ZIP et autres fichiers."),
        link, audio, button, paste_button, items], spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)))
    detect()

if __name__ == "__main__":
    ft.app(main, assets_dir="assets")
