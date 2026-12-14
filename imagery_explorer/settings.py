# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — Plugin settings.
Persists user preferences via QgsSettings (namespaced under 'imagery_explorer/').
"""

from qgis.core import QgsSettings

_NS = 'imagery_explorer'


class Settings:
    """
    Access plugin settings via QgsSettings.

    Usage:
        s = Settings()
        s.max_results = 25  # saves immediately
        s.group_by_series   # bool
    """

    _DEFAULTS = {
        'max_results':      50,
        'auto_zoom':        True,
        'show_footprint':   True,
        'group_by_series':  True,
        # Which index a map click searches. Left on imagery so an existing
        # install keeps behaving as it did; the selector is in the panel.
        'dataset':          'imagery',
        # LINZ Basemaps API key used by the Add Basemap menu. This is the
        # same public key imagery.mutant.kiwi serves its basemaps with;
        # users with their own key can put it in Settings.
        'linz_api_key':     'd01KKYTMZXMFTE56FS0SE8BYXNT',
    }

    def __init__(self):
        self._qs = QgsSettings()

    @property
    def max_results(self) -> int:
        return int(self._get('max_results'))

    @max_results.setter
    def max_results(self, value: int) -> None:
        self._set('max_results', int(value))

    @property
    def auto_zoom(self) -> bool:
        return bool(self._get('auto_zoom'))

    @auto_zoom.setter
    def auto_zoom(self, value: bool) -> None:
        self._set('auto_zoom', bool(value))

    @property
    def show_footprint(self) -> bool:
        return bool(self._get('show_footprint'))

    @show_footprint.setter
    def show_footprint(self, value: bool) -> None:
        self._set('show_footprint', bool(value))

    @property
    def group_by_series(self) -> bool:
        """Group loaded COG layers under a named layer tree group per series."""
        return bool(self._get('group_by_series'))

    @group_by_series.setter
    def group_by_series(self, value: bool) -> None:
        self._set('group_by_series', bool(value))

    @property
    def linz_api_key(self) -> str:
        """LINZ Basemaps API key, from basemaps.linz.govt.nz."""
        return str(self._get('linz_api_key')).strip()

    @linz_api_key.setter
    def linz_api_key(self, value: str) -> None:
        self._set('linz_api_key', str(value).strip())

    @property
    def dataset(self) -> str:
        """Key into fgb_query.DATASETS — which index a map click searches."""
        return str(self._get('dataset'))

    @dataset.setter
    def dataset(self, value: str) -> None:
        self._set('dataset', str(value))

    def _key(self, name: str) -> str:
        return f'{_NS}/{name}'

    def _get(self, name: str):
        return self._qs.value(self._key(name), self._DEFAULTS[name])

    def _set(self, name: str, value) -> None:
        self._qs.setValue(self._key(name), value)
