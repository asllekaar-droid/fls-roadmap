import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch, Mock

import delivery
import private_clock as clock
from roadmap import day_data, window_status


class PrivateClockTests(unittest.TestCase):
    def test_daily_parent_correction_and_shared_core(self):
        for day in [date(2026,11,30),date(2026,12,4)]:
            specs=clock.report_specs(day)
            self.assertEqual([s['key'] for s in specs],['daily','dc2','dc3'])
            _,rows=day_data(day)
            self.assertEqual([s['q'] for s in specs[0]['segments'] if s['selected']],
                             [r['q'] for r in rows if window_status(r)])
            for spec,parent in zip(specs[1:],[rows[1],rows[2]]):
                self.assertEqual([s['q'] for s in spec['segments'] if s['selected']],
                                 [h['q'] for h in parent['hits']])
                self.assertEqual(spec['segments'][0]['start'],parent['start'])

    def test_sunday_weekly_and_friday_x(self):
        specs=clock.report_specs(date(2026,11,29))
        self.assertEqual(len(specs),4)
        weekly=specs[-1]
        self.assertEqual(weekly['day'],date(2026,11,30))
        friday=weekly['segments'][-1]
        self.assertEqual(friday['q'],0)
        self.assertFalse(friday['selected'])
        self.assertTrue(all(not s['selected'] for report in specs[:3] for s in report['segments']))

    def test_tehran_schedule_and_dst(self):
        for dt in [datetime(2026,3,9,2,30,tzinfo=timezone.utc),
                   datetime(2026,11,29,2,45,tzinfo=timezone.utc)]:
            self.assertEqual(clock.scheduled_date(dt),dt.date())
        self.assertEqual(clock.scheduled_date(datetime(2026,11,30,0,5,tzinfo=timezone.utc)),date(2026,11,29))

    def test_channel_default_and_private_receipts_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.png';path.write_bytes(b'image')
            with patch.object(delivery,'find_receipt',return_value=None) as lookup:
                send=Mock(return_value={'chat_id':clock.PRIVATE_CHAT_ID,'message_id':7})
                delivery.deliver(path,'caption',send,expected_chat_id=clock.PRIVATE_CHAT_ID)
                self.assertEqual(lookup.call_args.args[2],clock.PRIVATE_CHAT_ID)
                with self.assertRaises(SystemExit):
                    delivery.deliver(path,'caption',send)  # Default remains the channel.
                self.assertEqual(lookup.call_args.args[2],delivery.CHANNEL_ID)

    def test_private_destination_guard(self):
        with patch.dict('os.environ',{'TELEGRAM_BOT_TOKEN':'test'}):
            with patch('requests.get') as get, patch('requests.post') as post:
                get.return_value.json.return_value={'ok':True,'result':{'id':-123,'type':'channel'}}
                with self.assertRaises(SystemExit):
                    clock.send_private('unused.png','caption')
                post.assert_not_called()


if __name__=='__main__':
    unittest.main()
