"""Nombre anterior de NutriCraft (v1.0). Se mantiene por compatibilidad: `import nutriuax` y `nutriuax.<módulo>`
cargan los módulos de `nutricraft`. Se retirará en una versión futura: usa `import nutricraft`."""
from __future__ import annotations

import importlib
import sys
import warnings

import nutricraft as _nc

warnings.warn("«nutriuax» ahora se llama «nutricraft»: actualiza tus imports (import nutricraft)", DeprecationWarning,
              stacklevel=2)

__version__ = _nc.__version__


def __getattr__(nombre: str):
    modulo = importlib.import_module(f"nutricraft.{nombre}")
    sys.modules[f"nutriuax.{nombre}"] = modulo
    return modulo


class _Alias:
    """Hace que `import nutriuax.composicion` devuelva el mismo módulo que `nutricraft.composicion`."""

    @staticmethod
    def find_spec(fullname, path=None, target=None):
        if fullname.startswith("nutriuax."):
            import importlib.util

            real = "nutricraft." + fullname.split(".", 1)[1]
            spec = importlib.util.find_spec(real)
            if spec is None:
                return None
            return importlib.util.spec_from_loader(fullname, _Cargador(real))
        return None


class _Cargador:
    def __init__(self, real: str):
        self.real = real

    def create_module(self, spec):
        return importlib.import_module(self.real)

    def exec_module(self, module):
        return None


if not any(isinstance(f, type) and f is _Alias for f in sys.meta_path):
    sys.meta_path.insert(0, _Alias)
