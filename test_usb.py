"""Bancada sem hardware. Endereços e portas observados no BTV B13."""
import ctypes
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import monitor
import radio


class Portas(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sys = Path(folder.name)
        self.rows = json.loads(Path('presets.json').read_text())
        self.a, self.b = radio.channel_ports(self.rows, 'eth0')
        self.nodes = []
        for mock in (patch.object(radio, 'USB_SYS', self.sys),
                     patch.object(radio, 'usb_order', return_value=self.nodes)):
            mock.start()
            self.addCleanup(mock.stop)

    def connect(self, port, number):
        path = self.sys / port
        path.mkdir(exist_ok=True)
        (path/'devnum').write_text(str(number))
        node = f'/dev/bus/usb/001/{number:03d}'
        self.nodes.append(node)
        return node

    def test_map(self):
        self.assertEqual((self.a, self.b), ('1-2', '1-1.4'))
        self.assertEqual(radio.channel_ports(self.rows[::-1], True), (self.b, self.a))
        self.assertEqual(radio.channel_ports(self.rows, False), (None, None))
        self.assertEqual(radio.channel_ports(self.rows, True, '2-3,2-4.2'), ('2-3','2-4.2'))
        for bad in ('','1-1,1-1','1-2,../a','1-2','1-1,1-2,1-3'):
            with self.assertRaises(ValueError):
                radio.channel_ports(self.rows, True, bad)
        self.rows[0]['device'] = 'SENTINELA'
        self.assertEqual(radio.channel_ports(self.rows, True), (None,None))

    def test_each_port_alone_has_exclusive_access_to_device_zero(self):
        for idx, port in enumerate((self.a, self.b)):
            node = self.connect(port, 67)
            self.assertEqual(radio.port_target(port), ('0', node))
            with patch('radio.subprocess.Popen') as proc, self.assertRaises(radio.PortError):
                next(radio.stream(self.rows[1-idx], port=(self.b, self.a)[idx]))
            proc.assert_not_called()
            (self.sys/port/'devnum').unlink()
            self.nodes.clear()

    def test_reconnect_and_enumeration_reversed(self):
        b = self.connect(self.b, 60)
        a = self.connect(self.a, 62)
        self.assertEqual(radio.port_target(self.a), ('1', a))
        self.nodes.reverse()
        self.assertEqual(radio.port_target(self.a), ('0', a))
        self.assertEqual(radio.port_target(self.b), ('1', b))
        self.nodes.remove(a)
        with self.assertRaises(radio.PortError):
            radio.port_target(self.a)
        self.assertEqual(radio.port_target(self.b), ('0', b))
        new = self.connect(self.a, 72)
        self.assertEqual(radio.port_target(self.a), ('1', new))
        self.assertEqual(radio.port_target(self.b), ('0', b))

    def test_verify_real_open_fd_and_reject_renumber(self):
        node = self.connect(self.b, 60)
        fd_dir = self.sys/'proc'
        fd_dir.mkdir()
        (fd_dir/'4').symlink_to(node)
        (fd_dir/'5').symlink_to('pipe:[9]')
        with patch.object(Path,'iterdir',side_effect=lambda: iter(fd_dir.glob('*'))):
            radio.check_port(123, self.b, node)
            self.connect(self.b, 71)
            with self.assertRaises(radio.PortError):
                radio.check_port(123, self.b, node)

    def test_wrong_handle_never_publishes_iq_or_audio(self):
        self.connect(self.b, 60)
        other = self.connect(self.a, 62)
        with patch('radio.subprocess.Popen') as proc, patch('radio.read_block'), \
                patch('radio.os.readlink', return_value=other), patch('radio.inspect') as inspect:
            import os
            proc.return_value.__enter__.return_value.pid = os.getpid()
            with self.assertRaises(radio.PortError):
                next(radio.stream(self.rows[1], port=self.b))
            inspect.assert_not_called()
            self.assertEqual(proc.call_args.args[0][2:5], ['0','-f','90844000'])
            self.assertEqual(self.rows[1]['device'], '1')

    def test_no_duplicate_alert_and_recovery(self):
        events = []
        app = monitor.Monitor(self.rows, events.append, live=True, ports=(self.a,self.b))
        sample = dict(rf=-20, clip=0, pilot=-23, audio=-10, rds=-31)
        def recovered():
            yield sample
            raise KeyboardInterrupt
        with patch('radio.stream',side_effect=[OSError('EOF'),radio.PortError('ausente'),recovered()]) as stream, \
                patch('monitor.time.sleep'), self.assertRaises(KeyboardInterrupt):
            monitor.worker(app, 1)
        self.assertEqual([call.args[2] for call in stream.call_args_list], [self.b]*3)
        self.assertEqual(len(events), 2)
        self.assertIn(self.b, events[0])
        self.assertIn('NORMALIZADO', events[1])
        self.assertIsNone(app.channels[1].error)
        self.assertIsNone(app.channels[0].m)


class LibUSB(unittest.TestCase):
    def test_library_order_skips_hub_and_ble(self):
        lib = MagicMock()
        ptr = ctypes.c_void_p
        table = (ptr * 4)(2, 62, 4, 60)
        def devices(ctx, out):
            ctypes.cast(out, ctypes.POINTER(ctypes.POINTER(ptr)))[0] = table
            return 4
        def descriptor(dev, data):
            desc = ctypes.cast(data,ctypes.POINTER(radio._Descriptor)).contents
            desc.vendor, desc.product = (0x0bda,0x2838) if dev.value>=60 else (0x1a40,0x0101)
            return 0
        lib.libusb_init.return_value = 0
        lib.libusb_get_device_list.side_effect = devices
        lib.libusb_get_device_descriptor.side_effect = descriptor
        lib.libusb_get_bus_number.return_value = 1
        lib.libusb_get_device_address.side_effect = lambda d: d.value
        with patch('ctypes.CDLL', return_value=lib):
            self.assertEqual(radio.usb_order(), ['/dev/bus/usb/001/062','/dev/bus/usb/001/060'])
        lib.libusb_exit.assert_called_once()
        lib.libusb_free_device_list.assert_called_once()
