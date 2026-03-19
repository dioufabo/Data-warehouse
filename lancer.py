#!/usr/bin/env python3
"""
Lanceur unique DataWarehouse
- Démarre Flask sur le port 8080
- Démarre un serveur HTTP NO-CACHE pour index.html sur le port 8000
- Ouvre le navigateur automatiquement
"""
import subprocess, sys, time, os, threading, webbrowser
import http.server, socketserver

PORT_FLASK = 8080
PORT_WEB   = 8000
DIR        = os.path.dirname(os.path.abspath(__file__))


# ── Serveur HTTP avec en-têtes no-cache ──────────────────────────────
class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    """Désactive le cache navigateur pour que les mises à jour soient toujours visibles."""

    def end_headers(self):
        # Forcer le rechargement complet à chaque requête
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma',        'no-cache')
        self.send_header('Expires',       '0')
        super().end_headers()

    def log_message(self, format, *args):
        # Silencieux sauf erreurs
        if args and str(args[1]) not in ('200', '304'):
            super().log_message(format, *args)


def run_flask():
    subprocess.run(
        [sys.executable, 'app.py', '--port', str(PORT_FLASK)],
        cwd=DIR
    )


def run_web():
    os.chdir(DIR)
    with socketserver.TCPServer(('', PORT_WEB), NoCacheHandler) as httpd:
        httpd.serve_forever()


if __name__ == '__main__':
    print('=' * 52)
    print('   DataWarehouse Décisionnel')
    print('=' * 52)
    print(f'\n🔵  Flask  → http://localhost:{PORT_FLASK}')
    print(f'🌐  Web    → http://localhost:{PORT_WEB}/index.html')
    print('\n   Ctrl+C pour arrêter\n')

    # Lancer Flask en arrière-plan
    threading.Thread(target=run_flask, daemon=True).start()

    # Lancer le serveur HTML no-cache en arrière-plan
    threading.Thread(target=run_web,   daemon=True).start()

    # Attendre que Flask soit prêt (max 10 sec)
    import urllib.request
    for _ in range(20):
        try:
            urllib.request.urlopen(f'http://localhost:{PORT_FLASK}/api/health', timeout=1)
            print('✅  Flask prêt')
            break
        except Exception:
            time.sleep(0.5)

    time.sleep(0.3)

    # Ouvrir le navigateur avec un paramètre ?v= pour contourner le cache
    import random
    v = random.randint(10000, 99999)
    url = f'http://localhost:{PORT_WEB}/index.html?v={v}'
    webbrowser.open(url)
    print(f'🌐  Navigateur ouvert sur {url}')
    print('   (Si rien ne s\'ouvre, copiez-collez cette URL)\n')

    # Garder le script actif
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print('\n👋  Arrêt du serveur.')
