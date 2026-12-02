import logging
import os
import sys
import traceback

import atualizador
import notifier
import sync_engine
from gui import App

os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/sync.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)


def main():
    if "--sync" in sys.argv:
        info = atualizador.verificar_atualizacao()
        if info:
            versao, url = info
            logging.info(f"Atualização encontrada ({versao}); aplicando antes de sincronizar")
            atualizador.aplicar_atualizacao(versao, url, argumentos_relancar=["--sync"])
            return
        try:
            sync_engine.executar_sincronizacao()
        except Exception:
            # Sem isso, o traceback ia pro stderr — que não existe no .exe
            # (console=False) — e a falha sumia sem deixar rastro nem e-mail.
            logging.exception("Sincronização abortada por erro inesperado")
            try:
                notifier.enviar_falha(traceback.format_exc())
            except Exception:
                logging.exception("Falha ao enviar e-mail avisando do erro na sincronização")
            sys.exit(1)
    else:
        App().mainloop()


if __name__ == "__main__":
    main()
