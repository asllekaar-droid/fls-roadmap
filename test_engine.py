import unittest
from unittest.mock import patch
import roadmap
from datetime import date, timedelta
from roadmap import at, quarters, classify, day_data, month_anchor, roadmap_caption, window_status, context_sentence, mc_context

class TimeEngineTests(unittest.TestCase):
    def test_next_is_not_important(self):
        for day in [date(2026,10,21),date(2026,10,27)]:
            root,_=day_data(day)
            self.assertFalse(root['s'])
            root['next_only']=True  # Legacy flags must not grant importance.
            self.assertEqual(window_status(root),'')
            self.assertNotIn('NEXT',roadmap_caption('daily',day))
            self.assertIn('کاندید تشکیل سقف و کف (MC) نیست',context_sentence(root,'(MC)'))

    def test_own_s_class_is_required(self):
        for cls in ['', 'S3', 'S6', 'S9']:
            self.assertEqual(bool(window_status({'s':cls})), bool(cls))
        root,rows=day_data(date(2026,10,19))
        self.assertEqual([r['q'] for r in rows if window_status(r)],[2])
        self.assertTrue(all(not r['next_only'] for r in rows))
        self.assertTrue(all(root['start'] <= hit['start'] < at(date(2026,10,19))
                            for row in rows for hit in row['hits']))

    def test_renderers_show_only_primary_cards(self):
        for render,day in [(roadmap.daily,date(2026,10,27)),
                           (roadmap.weekly,date(2026,10,24)),
                           (roadmap.monthly,date(2026,10,1))]:
            with self.subTest(render=render.__name__):
                with patch.object(roadmap,'Canvas') as canvas:
                    canvas.return_value.h=2000
                    render(day,'unused.png')
                    for call in canvas.return_value.card.call_args_list:
                        title=call.args[3][0]
                        self.assertTrue(any(s in title for s in ['S3','S6','S9']),title)
                        self.assertNotIn('NEXT',title)
                    for call in canvas.return_value.circle.call_args_list:
                        item=call.args[3]
                        self.assertEqual(bool(window_status(item)),item['s'] in ['S3','S6','S9'])

    def test_friday_reference(self):
        root, rows = day_data(date(2026,10,16))
        self.assertEqual(root['q'],0)
        self.assertEqual([(r['q'],r['s']) for r in rows],[(1,''),(2,''),(3,'S9'),(4,'')])
        hits=[(r['q'],h['q'],h['s']) for r in rows for h in r['hits'] if not h.get('carry_in')]
        self.assertEqual(hits,[(1,3,'S6'),(2,2,'S6'),(3,1,'S6'),(3,4,'S9'),(4,3,'S9')])
    def test_wednesday_reference(self):
        root,rows=day_data(date(2026,10,14))
        self.assertEqual(root['s'],'S9')
        self.assertEqual([r['s'] for r in rows],['S6','','','S9'])
        self.assertFalse(rows[1]['next_only'])
    def test_month_anchor(self):
        self.assertEqual(month_anchor(date(2026,10,1)),at(date(2026,10,4)))
        self.assertEqual(quarters(at(date(2026,10,4))-timedelta(seconds=1))['MC'],4)
        self.assertEqual(quarters(at(date(2026,10,4)))['MC'],1)
        self.assertEqual(quarters(at(date(2026,10,11)))['MC'],2)
        self.assertEqual(month_anchor(date(2026,6,1)),at(date(2026,6,7)))
    def test_monday_mc3_sunday_boundary(self):
        boundary = at(date(2026,10,18))
        self.assertEqual(quarters(boundary-timedelta(seconds=1))['MC'],2)
        self.assertEqual(quarters(boundary)['MC'],3)
        root,rows=day_data(date(2026,10,19))
        self.assertEqual(root['values'],[4,3,1])
        self.assertEqual(rows[1]['values'],[3,1,2])
        self.assertEqual(rows[1]['s'],'S6')
        self.assertEqual([r['s'] for r in rows],['','S6','',''])
        self.assertFalse(rows[2]['next_only'])
    def test_zero_class_and_yearly(self):
        self.assertEqual(classify([2,0,1],1),'')
        self.assertEqual(classify([4,2,0],0),'')
        self.assertEqual(classify([4,4,4],4),'S3')
        self.assertEqual(quarters(at(date(2026,4,1)))['3M'],2)
        self.assertEqual(quarters(at(date(2027,1,1)))['4Y'],1)
    def test_dst_local_boundaries(self):
        for day in [date(2026,3,9),date(2026,11,2)]:
            root,rows=day_data(day)
            self.assertEqual([r['start'].hour for r in rows],[18,0,6,12])
            self.assertEqual([r['q'] for r in rows],[1,2,3,4])

    def test_month_runs_until_next_q1_including_x(self):
        self.assertEqual(roadmap.active_month_anchor(at(date(2026,7,1))),at(date(2026,6,7)))
        self.assertEqual(quarters(at(date(2026,7,1)))['MC'],4)
        self.assertEqual(quarters(at(date(2026,7,5)))['MC'],1)
        self.assertEqual(quarters(at(date(2026,11,29)))['MC'],0)
        self.assertEqual(quarters(at(date(2026,12,1)))['MC'],0)
        self.assertEqual(roadmap.active_month_anchor(at(date(2026,12,6))-timedelta(seconds=1)),at(date(2026,11,1)))
        self.assertEqual(quarters(at(date(2026,12,6)))['MC'],1)

    def test_monthly_report_sunday_only(self):
        for day in [date(2026,10,4),date(2026,11,1),date(2026,12,6)]:
            self.assertTrue(roadmap.monthly_report_due(at(day,0)))
        for day in [date(2026,11,29),date(2026,12,1),date(2026,12,5)]:
            self.assertFalse(roadmap.monthly_report_due(at(day,0)))

    def test_sunday_batch_and_dst_slots(self):
        from datetime import datetime, timezone
        for day, hour in [('2026-03-08',5),('2026-07-05',4),
                          ('2026-11-01',4),('2026-12-06',5)]:
            sunday = date.fromisoformat(day)
            now = datetime.combine(sunday, datetime.min.time(), timezone.utc).replace(hour=hour+2)
            reports = roadmap.scheduled_reports(now, f'0 {hour} * * 0')
            self.assertEqual([d for mode,d in reports if mode=='daily'],
                             [(sunday+timedelta(days=i)).isoformat() for i in range(1,6)])
            self.assertEqual(sum(mode=='monthly' for mode,d in reports),
                             int(roadmap.month_anchor(sunday).date()==sunday))
            self.assertEqual(reports, roadmap.scheduled_reports(now, f'15 {hour} * * 0'))
            self.assertEqual(roadmap.scheduled_reports(now, f'0 {9-hour} * * 0'), [])

    def test_caption_cycle_ranges(self):
        self.assertIn('06 Dec 2026 18:00 – 03 Jan 2027 18:00',
                      roadmap_caption('monthly',date(2026,12,6)))
        self.assertIn('MC X Week',roadmap_caption('weekly',date(2026,11,29)))
        self.assertTrue(roadmap_caption('daily',date(2026,12,4)).startswith('Friday ('))

    def test_dynamic_skip_examples_and_table(self):
        base = {'4Y':4,'3M':2,'MC':4,'WC':1,'DC':3,'90m':2}
        for mc,wc,dc_cycles,ninety_cycles in [
            (4,1,['MC','WC','DC'],['WC','DC','90m']),
            (4,0,['3M','MC','DC'],['MC','DC','90m']),
            (0,1,['3M','WC','DC'],['WC','DC','90m']),
            (0,0,['4Y','3M','DC'],['3M','DC','90m'])]:
            qs=dict(base,MC=mc,WC=wc)
            for target,expected in [('DC',dc_cycles),('90m',ninety_cycles)]:
                cycles,values=roadmap.sxn_inputs(target,qs)
                self.assertEqual(cycles,expected)
                self.assertEqual(values,[qs[k] for k in expected])
        _,values=roadmap.sxn_inputs('DC',dict(base,MC=0,WC=0))
        self.assertEqual(classify(values,3),'S9')
        _,values=roadmap.sxn_inputs('90m',dict(base,WC=0))
        self.assertEqual(classify(values,2),'S9')

    def test_hierarchy_limits_target_x_and_nested_skips(self):
        qs=dict.fromkeys(roadmap.SXN_HIERARCHY,0)
        qs.update({'4Y':4,'3M':2,'Pico':3})
        self.assertEqual(roadmap.sxn_inputs('Pico',qs),(['4Y','3M','Pico'],[4,2,3]))
        self.assertEqual(roadmap.sxn_inputs('Nano',qs),([],[]))
        self.assertEqual(roadmap.sxn_inputs('3M',qs),([],[]))
        self.assertEqual(roadmap.sxn_inputs('4Y',qs),([],[]))
        qs['4Y']=0
        qs['16Y']=4  # Must not extend above 4Y.
        self.assertEqual(roadmap.sxn_inputs('Pico',qs),([],[]))
        self.assertEqual(classify([1,2],2),'')

    def test_shared_state_on_friday_and_mc_x(self):
        for day in [date(2026,10,16),date(2026,11,30),date(2026,12,4)]:
            root,rows=day_data(day)
            for item in [root]+rows+[h for row in rows for h in row['hits']]:
                if item['s']:
                    self.assertEqual(len(set(item['cycles'])),3)
                    self.assertEqual(len(item['values']),3)
                    self.assertTrue(all(q in (1,2,3,4) for q in item['values']))
                    self.assertEqual(item['cycles'][-1],item['kind'])
                    self.assertEqual(item['s'],classify(item['values'],item['q']))

if __name__=='__main__':unittest.main()



