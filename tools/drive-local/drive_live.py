"""Bounded metadata MCP on the existing Windows drive. No shell or user paths."""
import os
import re
import sys
from pathlib import Path

if not (os.name == "nt" and sys.flags.isolated and sys.flags.dont_write_bytecode
        and sys.flags.no_site and sys.argv[1:] in (["sender"], ["reader"])):
    raise SystemExit(2)
sys.path.append(str(Path(__file__).parent))
from videos_stdio import serve
from live_catalog import CATEGORIES, Catalog
from video_batch import batch
from native_link import probe

FOLDER = {"folder": dict(type="string", enum=[f"{n:02}" for n in range(1, 14)])}
SEARCH = dict(FOLDER, category=dict(type="string", enum=list(CATEGORIES)))
REFERENCE = {"ref": dict(type="string", pattern="^[a-f0-9]{32}$", maxLength=32)}


class Live:
    def __init__(self, role):
        self.role = role
        self.view = Catalog()
        self.actions = {
            "td_live_folders": ("Carpetas visibles en el montaje local", {}, self.view.folders),
            "td_live_files": ("Metadatos visibles con referencias de sesión", FOLDER, self.view.files),
            "td_live_search": ("Filtrar una carpeta por clase estimada de extensión", SEARCH,
                               self.view.search),
            "td_live_metadata": ("Revalidar una ficha de esta sesión sin abrir contenido", REFERENCE,
                                 self.view.metadata),
            "td_organize_preview": ("Sugerir secciones por clase sin identificar ni mover objetos",
                                    FOLDER, self.view.organize),
            "td_live_analysis": ("Clases y coincidencias de tamaño, sin leer contenido", FOLDER,
                                 self.view.analyze),
            "td_live_scope": ("Consulta nativa privada, solo en binario habilitado", {},
                              lambda: probe(self.role)),
        }
        if role == "sender":
            self.actions["td_live_videos"] = ("Plan de Descargas y margen de C sin abrir videos", {}, batch)

    def authorize(self):
        if self.role not in ("sender", "reader"):
            raise PermissionError

    def catalog(self):
        return [dict(name=n, description=d, inputSchema=dict(type="object", properties=p,
                     required=list(p), additionalProperties=False),
                     annotations=dict(readOnlyHint=True, destructiveHint=False,
                                      idempotentHint=True, openWorldHint=False))
                for n, (d, p, _) in self.actions.items()]

    def query(self, name, args):
        self.authorize()
        if type(name) is not str or name not in self.actions or type(args) is not dict:
            raise ValueError
        _, schema, action = self.actions[name]
        if set(args) != set(schema):
            raise ValueError
        for key, rule in schema.items():
            value = args[key]
            if type(value) is not str:
                raise ValueError
            if "enum" in rule:
                if value not in rule["enum"]:
                    raise ValueError
            elif len(value) > rule["maxLength"] or not re.fullmatch(rule["pattern"], value):
                raise ValueError
        try:
            data = action(**args)
            return dict(data, role=self.role, can_send=False, can_remove=False)
        except Exception:
            raise PermissionError from None


live = Live(sys.argv[1])
raise SystemExit(serve(live, live.catalog, "td-drive-live"))
