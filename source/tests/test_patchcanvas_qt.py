#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Clara contributors
# SPDX-License-Identifier: GPL-2.0-or-later

# Offscreen Qt checks for patchcanvas cable cleanup and group z-order.

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend"))

try:
    from qt_compat import QApplication, QGraphicsView, QImage, QPainter, QRectF
except ImportError:
    print("patchcanvas_qt: skipped (no PyQt)")
    sys.exit(0)

_app = QApplication.instance() or QApplication([])

try:
    from patchcanvas import patchcanvas
    from patchcanvas.canvascontainer import CanvasContainer
    from patchcanvas.scene import PatchScene
except Exception as exc:  # pragma: no cover - CI without Qt
    print("patchcanvas_qt: skipped (%s)" % exc)
    sys.exit(0)

_view = QGraphicsView()
_scene = PatchScene(None, _view)
_view.setScene(_scene)
patchcanvas.init("Carla2", _scene, lambda *args: None, False)
canvas = patchcanvas.canvas


def reset():
    for group in list(canvas.group_list):
        patchcanvas.removeGroup(group.group_id)
    for connection in list(canvas.connection_list):
        canvas.connection_list.remove(connection)
    canvas.last_connection_id = 0


def add_group(name, group_id):
    patchcanvas.addGroup(group_id, name, patchcanvas.SPLIT_NO, patchcanvas.ICON_APPLICATION)
    return canvas.group_list[-1].widgets[0]


def test_remove_port_prunes_cables():
    reset()
    add_group("A", 1)
    add_group("B", 2)
    patchcanvas.addPort(1, 0, "out", patchcanvas.PORT_MODE_OUTPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.addPort(2, 0, "in", patchcanvas.PORT_MODE_INPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.connectPorts(1, 1, 0, 2, 0)
    assert len(canvas.connection_list) == 1
    patchcanvas.removePort(1, 0)
    assert canvas.connection_list == [], "cable lingered after removePort"


def test_remove_group_prunes_cables():
    reset()
    add_group("A", 1)
    add_group("B", 2)
    patchcanvas.addPort(1, 0, "out", patchcanvas.PORT_MODE_OUTPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.addPort(2, 0, "in", patchcanvas.PORT_MODE_INPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.connectPorts(1, 1, 0, 2, 0)
    assert len(canvas.connection_list) == 1
    patchcanvas.removeGroup(1)
    assert canvas.connection_list == [], "cable lingered after removeGroup"


def test_disconnect_after_ports_gone():
    reset()
    add_group("B", 2)
    patchcanvas.addPort(2, 1, "out", patchcanvas.PORT_MODE_OUTPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.addPort(2, 2, "in", patchcanvas.PORT_MODE_INPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.connectPorts(1, 2, 1, 2, 2)
    assert len(canvas.connection_list) == 1
    canvas.port_list[:] = [
        port for port in canvas.port_list if not (port.group_id == 2 and port.port_id in (1, 2))
    ]
    patchcanvas.disconnectPorts(1)
    assert canvas.connection_list == []


def test_group_raises_as_one_node():
    reset()
    b = add_group("B", 2)
    c = add_group("C", 3)
    patchcanvas.addPort(2, 1, "out", patchcanvas.PORT_MODE_OUTPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.addPort(3, 0, "in", patchcanvas.PORT_MODE_INPUT, patchcanvas.PORT_TYPE_AUDIO_JACK)
    patchcanvas.connectPorts(1, 2, 1, 3, 0)
    assert len(canvas.connection_list) == 1

    container = CanvasContainer("c1", "Group 1")
    _scene.addItem(container)
    container.addItem(b)
    container.addItem(c)

    container.raiseMembers(b)
    assert container.zValue() < b.zValue()
    assert container.zValue() < c.zValue()
    assert abs(b.zValue() - c.zValue()) == 1
    assert b.zValue() > c.zValue(), "focused member must top its group"
    line_z = canvas.connection_list[0].widget.zValue()
    assert line_z > max(b.zValue(), c.zValue()), "attached cable must ride above the group"

    old_frame = container.zValue()
    old_top = max(b.zValue(), c.zValue())
    container.raiseMembers(c)
    assert container.zValue() > old_frame, "frame climbs with its group"
    assert b.zValue() > old_top and c.zValue() > old_top
    assert c.zValue() > b.zValue()
    line_z = canvas.connection_list[0].widget.zValue()
    assert line_z > max(b.zValue(), c.zValue())
    _scene.removeItem(container)


def test_xray_paints_occluded_wireframe():
    reset()
    a = add_group("A", 1)
    b = add_group("B", 2)
    a.setPos(100, 100)
    b.setPos(140, 120)
    b.setZValue(a.zValue() + 5)

    def render(enabled):
        _scene.set_xray_enabled(enabled)
        image = QImage(600, 400, QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        _scene.render(painter, QRectF(0, 0, 600, 400), QRectF(0, 0, 600, 400))
        painter.end()
        return image

    plain = render(False)
    xray = render(True)
    assert plain != xray, "xray mode did not paint an overlay for the occluded node"

    # Style options are honored: a thick solid line differs from the dashed default.
    saved = (patchcanvas.options.xray_stroke, patchcanvas.options.xray_thickness, patchcanvas.options.xray_opacity)
    patchcanvas.options.xray_stroke = "solid"
    patchcanvas.options.xray_thickness = 8
    patchcanvas.options.xray_opacity = 100
    styled = render(True)
    patchcanvas.options.xray_stroke, patchcanvas.options.xray_thickness, patchcanvas.options.xray_opacity = saved
    _scene.set_xray_enabled(False)
    assert styled != xray, "xray style options did not change the overlay"


def main():
    test_remove_port_prunes_cables()
    test_remove_group_prunes_cables()
    test_disconnect_after_ports_gone()
    test_group_raises_as_one_node()
    test_xray_paints_occluded_wireframe()
    print("patchcanvas_qt: all checks passed")


if __name__ == "__main__":
    main()
