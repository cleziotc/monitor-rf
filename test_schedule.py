"""Agendamento do Telegram com relógio controlado, sem rede e sem credenciais reais."""
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import monitor


class Schedule(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.now = dt.datetime(2026,12,22,7,59,59,tzinfo=monitor.BRASILIA)
        self.cfg = dict(enabled=True, owner='123', chat='', token='123456:'+'x'*36,
                        daily_enabled=True, daily_time='08:00')
        self.bot = monitor.Bot(self.home)
        self.report = monitor.daily_notice(int(self.now.timestamp()),
            [(1,'FM A',88.3),(2,'FM B',91.1)],[],[])
        self.radio = Mock()
        self.radio.daily.return_value = self.report
        api = patch('monitor.tg_api')
        self.api = api.start()
        self.addCleanup(api.stop)

    def save(self, **changes):
        with patch('monitor.brasilia_now',return_value=self.now):
            return self.bot.configure(dict(self.cfg,**changes))

    def tick(self, **delta):
        self.now += dt.timedelta(**delta)
        return self.bot.schedule_once(self.radio,self.now)

    def test_upgrade_disabled_by_default(self):
        legacy = {k:self.cfg[k] for k in ('owner','token','enabled','chat')}
        legacy['chat'] = legacy['owner']
        monitor.write_json(self.bot.path,legacy)
        self.bot = monitor.Bot(self.home)
        self.assertFalse(self.bot.public()['daily_enabled'])
        self.assertFalse(self.tick(hours=3))
        self.radio.daily.assert_not_called()
        self.save(token='',daily_time='13:00')
        self.assertEqual(self.bot.config['token'],self.cfg['token'])
        self.assertNotIn('token',self.bot.public())
        self.assertEqual(monitor.Bot(self.home).public()['daily_time'],'13:00')

    def test_reboot_outage_and_next_day(self):
        self.save()
        self.assertFalse(self.tick())
        self.assertTrue(self.tick(seconds=1))
        self.assertFalse(self.tick(seconds=5))
        self.bot = monitor.Bot(self.home)
        self.assertFalse(self.tick(minutes=1))
        self.radio.daily.assert_called_once_with(1)
        sent = []
        self.bot.queue.flush(sent.append)
        self.assertEqual(sent,[self.report])
        self.assertEqual(sent[0].graphic,self.report.graphic)
        self.bot = monitor.Bot(self.home)
        self.assertFalse(self.tick(hours=1))
        self.save(daily_time='10:00')
        self.assertFalse(self.tick(hours=2))
        self.bot = monitor.Bot(self.home)
        self.assertTrue(self.tick(days=1))
        self.assertFalse(self.tick(minutes=10))

    def test_past_time_and_midnight(self):
        self.save(daily_time='00:00')
        self.assertFalse(self.tick())
        self.now=self.now.replace(hour=23,minute=59,second=59)
        self.assertTrue(self.tick(seconds=1))
        self.assertEqual(self.bot.queue.last_day,'2026-12-23')
        self.assertEqual(self.now.astimezone(dt.timezone.utc).hour,3)

    def test_unavailable_history_retries(self):
        self.save()
        self.radio.daily.side_effect=['Histórico indisponível',self.report]
        self.assertFalse(self.tick(seconds=2))
        self.assertTrue(self.tick(seconds=5))
        sent = []
        self.bot.queue.flush(sent.append)
        self.assertEqual(sent,[self.report])

    def test_group_and_cancel_preserves_alerts(self):
        self.save(chat='-100123')
        self.assertTrue(self.tick(seconds=1))
        self.bot.emit('Alerta')
        self.assertIn('-100123',self.bot.queue.path)
        self.save(chat='-100123',daily_enabled=False)
        self.assertFalse(self.tick(days=1))
        sent = []
        self.bot.queue.flush(sent.append)
        self.assertEqual(sent,['Alerta'])
        self.save(enabled=False)
        self.assertFalse(self.bot.public()['daily_enabled'])
        self.assertFalse(self.tick(days=1))

    def test_change_while_reading_history(self):
        self.save()
        def change(page):
            self.save(chat='-100456')
            return self.report
        self.radio.daily.side_effect=change
        self.assertFalse(self.tick(seconds=1))
        self.assertEqual(self.bot.queue.last_day,'')

    def test_invalid_schedules(self):
        for bad in ['24:00','12:60','7:05','12:00:01',None,'',123,'０８:００']:
            with self.assertRaises(ValueError):
                self.save(daily_time=bad)
        for value in (1,'true',None):
            with self.assertRaises(ValueError):
                self.save(daily_enabled=value)
        self.api.assert_not_called()
        self.assertFalse(self.bot.path.exists())

    def test_atomic_marker(self):
        self.save()
        q = self.bot.queue
        other = monitor.Queue(q.path)
        day='2026-12-22'
        with self.assertRaises(TypeError):
            q.put(monitor.Notice('a',{'bad':object()}),day)
        self.assertTrue(q.put(self.report,day))
        self.assertFalse(other.put(self.report,day))
        with sqlite3.connect(q.path) as db:
            self.assertEqual(db.execute('select count(*) from outbox').fetchone()[0],1)
