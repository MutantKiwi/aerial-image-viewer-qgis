# -*- coding: utf-8 -*-
"""
mutant.kiwi Topographic and Aerial Imagery Explorer — Background worker thread for FGB queries.

Runs the FlatGeobuf HTTP query in a QThread so the QGIS UI stays responsive
while the ~85MB FGB index is being queried over HTTP.
"""

from qgis.PyQt.QtCore import QThread, pyqtSignal, QObject


class QueryWorker(QObject):
    """
    Worker object (moved to a QThread) that performs a FGB spatial query.

    Signals:
        finished(list):  Query succeeded — list of feature property dicts
        error(str):      Query failed — error message string
    """

    finished = pyqtSignal(list)
    error    = pyqtSignal(str)

    def __init__(self, nztm_x: float, nztm_y: float, max_results: int = 50,
                 dataset: str = 'imagery'):
        super().__init__()
        self.nztm_x      = nztm_x
        self.nztm_y      = nztm_y
        self.max_results = max_results
        self.dataset     = dataset

    def run(self):
        """Execute the query. Called by the thread's started signal."""
        try:
            from .fgb_query import query_imagery
            results = query_imagery(self.nztm_x, self.nztm_y, self.max_results,
                                    dataset=self.dataset)
            self.finished.emit(results)
        except Exception as e:
            self.error.emit(str(e))


class QueryThread(QThread):
    """
    Convenience wrapper — creates and owns the thread + worker, wires signals,
    and exposes finished/error directly.

    Usage:
        self._thread = QueryThread(x, y)
        self._thread.finished.connect(self.on_results)
        self._thread.error.connect(self.on_error)
        self._thread.start()
    """

    finished = pyqtSignal(list)
    error    = pyqtSignal(str)

    def __init__(self, nztm_x: float, nztm_y: float, max_results: int = 50,
                 dataset: str = 'imagery', parent=None):
        super().__init__(parent)
        self._worker = QueryWorker(nztm_x, nztm_y, max_results, dataset)
        self._worker.moveToThread(self)
        self.started.connect(self._worker.run)
        self._worker.finished.connect(self.finished)
        self._worker.finished.connect(self.quit)
        self._worker.error.connect(self.error)
        self._worker.error.connect(self.quit)

    def __del__(self):
        self.quit()
        self.wait()
