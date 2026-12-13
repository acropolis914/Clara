#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

"""Modal used by the status-bar "WEB" chip to start/restart the socket server."""

from qt_compat import (
    QDialog, QDialogButtonBox, QLabel, QLineEdit, QPushButton, QSpinBox,
    QVBoxLayout, QHBoxLayout, Qt,
)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 11111


class WebControlDialog(QDialog):
    """Address + port + start/stop for the Socket.IO rack API."""

    def __init__(self, host_window, parent=None):
        super().__init__(parent or host_window)
        self.host_window = host_window
        self.setWindowTitle("Web rack server")
        self.setModal(True)

        host, port = host_window._webControlTarget()
        self._host_edit = QLineEdit(self)
        self._host_edit.setText(host)
        self._host_edit.setPlaceholderText(DEFAULT_HOST)

        self._port_spin = QSpinBox(self)
        self._port_spin.setRange(1024, 65535)
        self._port_spin.setValue(port)

        self._status = QLabel(self)
        self._status.setWordWrap(True)

        address_row = QHBoxLayout()
        address_row.addWidget(QLabel("Address", self))
        address_row.addWidget(self._host_edit, 1)
        address_row.addWidget(QLabel("Port", self))
        address_row.addWidget(self._port_spin)

        self._apply_btn = QPushButton(self)
        self._apply_btn.clicked.connect(self._apply)
        stop_btn = QPushButton("Stop", self)
        stop_btn.clicked.connect(self._stop)
        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.addWidget(self._apply_btn)
        buttons.addWidget(stop_btn)
        buttons.addStretch(1)
        buttons.addWidget(close_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(address_row)
        layout.addWidget(self._status)
        layout.addLayout(buttons)
        self.resize(360, 140)
        self._refresh()

    def _refresh(self):
        running = self.host_window._webControlRunning()
        self._apply_btn.setText("Restart" if running else "Start")
        host, port = self.host_window._webControlTarget()
        if running:
            self._status.setText("Running on http://%s:%d" % (host, port))
        else:
            self._status.setText("Server is off.")

    def _apply(self):
        host = self._host_edit.text().strip() or DEFAULT_HOST
        port = int(self._port_spin.value())
        error = self.host_window._startWebControl(host, port)
        if error:
            self._status.setText("Could not start: %s" % error)
        else:
            self._status.setText("Running on http://%s:%d" % (host, port))
        self._refresh()

    def _stop(self):
        self.host_window._stopWebControl()
        self._refresh()
