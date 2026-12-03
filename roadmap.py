"""FLS QT time engine and fixed-layout roadmap renderer. No price signals."""
import argparse
import calendar
import json
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
TEHRAN = ZoneInfo('Asia/Tehran')
COLORS = {0:'#607888',1:'#7B8490',2:'#C34A53',3:'#16876B',4:'#2465CD'}
NAVY, MUTED, LINE = '#0D2F5A', '#607888', '#91AFBD'
SXN_HIERARCHY = ('4Y', '3M', 'MC', 'WC', 'DC', '90m', 'Macro', 'Nano', 'Pico')


def sxn_inputs(kind, quarter_map):
    """Select distinct valid cycles from the target upward, stopping at 4Y.

    A target in QX cannot have its own SXn. Zero remains only the existing
    time engine's QX representation and is never included in the sum.
    Return HTF-to-LTF order for the existing classifier and report consumers.
    """
    index = SXN_HIERARCHY.index(kind)
    if quarter_map.get(kind) not in (1, 2, 3, 4):
        return [], []
    selected = []
    for cycle in reversed(SXN_HIERARCHY[:index + 1]):
        q = quarter_map.get(cycle)
        if q in (1, 2, 3, 4):
            selected.append((cycle, q))
        if len(selected) == 3:
            selected.reverse()
            return [cycle for cycle, _ in selected], [q for _, q in selected]
    return [], []


def at(day, hour=18):
    return datetime.combine(day, time(hour), NY)


def month_anchor(day):
    """Open the week of the first Monday of the requested calendar month."""
    first = day.replace(day=1)
    monday = first + timedelta(days=(-first.weekday()) % 7)
    return at(monday - timedelta(days=1))


def mc_month(anchor):
    """The month belongs to the opening week's Monday, not its Sunday."""
    return (anchor.date() + timedelta(days=1)).replace(day=1)


def next_month_anchor(anchor):
    return month_anchor(mc_month(anchor) + timedelta(days=32))


def active_month_anchor(st):
    st = st.astimezone(NY)
    # On a month-end Sunday, the upcoming Monday can start next month's MC.
    candidate = st.date() + timedelta(days=1)
    anchor = month_anchor(candidate)
    if st < anchor:
        anchor = month_anchor(candidate.replace(day=1) - timedelta(days=1))
    return anchor


def monthly_report_anchor(day):
    """Resolve the same upcoming Q1 open for the caption and image."""
    anchor = active_month_anchor(at(day))
    return anchor if anchor.date() == day else next_month_anchor(anchor)


def monthly_report_due(local):
    local = local.astimezone(NY)
    day = local.date()
    return (day.weekday() == 6 and local.hour == 0
            and active_month_anchor(at(day)).date() == day)



def scheduled_reports(now, cron):
    """Recover the nominal Sunday slot even when GitHub starts it late."""
    from datetime import timezone
    now = now.astimezone(timezone.utc)
    minute, hour = map(int, cron.split()[:2])
    nominal = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if nominal > now:
        nominal -= timedelta(days=1)
    while nominal.weekday() != 6:
        nominal -= timedelta(days=1)
    local = nominal.astimezone(NY)
    if local.weekday() != 6 or local.hour != 0:
        return []  # Inactive DST slot.
    day = local.date()
    reports = [('monthly', day.isoformat())] if monthly_report_due(local) else []
    reports.append(('weekly', day.isoformat()))
    reports.extend(('daily', (day + timedelta(days=i)).isoformat()) for i in range(1, 6))
    return reports


def quarters(st):
    st = st.astimezone(NY)
    year = st.year
    fy = (year-2023) % 4 + 1
    sy = ((year-2019)//4) % 4 + 1
    yearly = (st.month-1)//3 + 1
    anchor = active_month_anchor(st)
    week = (st.date()-anchor.date()).days//7
    boundary = anchor + timedelta(weeks=week)
    if st < boundary:
        week -= 1
    mc = week+1 if 0 <= week <= 3 else 0
    trading = st.date() + timedelta(days=st.hour >= 18)
    wc = trading.weekday()+1 if trading.weekday() < 4 else 0
    dc = ((st.hour-18) % 24)//6 + 1
    return {'4Y':fy,'16Y':sy,'3M':yearly,'MC':mc,'WC':wc,'DC':dc}


def classify(values, own):
    if own not in (1,2,3,4) or len(values) != 3 or any(q not in (1,2,3,4) for q in values):
        return ''
    total = sum(values)
    if total in (3,6,9):
        return f'S{total}'
    return 'S3' if values == [4,4,4] else ''


def state(kind, st, own=None):
    qs = quarters(st)
    q = qs[kind] if own is None else own
    qs[kind] = q
    cycles, vals = sxn_inputs(kind, qs)
    return {'kind':kind, 'q':q, 'values':vals, 'cycles':cycles, 's':classify(vals,q), 'start':st}


def day_data(day):
    start = at(day-timedelta(days=1))
    root = state('WC', start)
    rows = []
    for dc in range(1,5):
        st = start+timedelta(hours=6*(dc-1))
        item = state('DC',st)
        item['next_only'] = False
        hits = []
        for q in range(1,5):
            ns = st+timedelta(minutes=90*(q-1))
            hit = state('90m',ns,q)
            if hit['s']:
                hits.append(hit)
        item['hits'] = hits
        rows.append(item)
    return root, rows


def fmt(st):
    return st.strftime('%d %b %H:%M').upper()


def pair(q):
    left = f'Q{q-1}' if q>1 else 'prev Q4'
    return f'({left}~Q{q})'


def window_status(item):
    # Only this quarter's own SXn class determines importance.
    return 'primary' if item['s'] in ('S3', 'S6', 'S9') else ''


def cycle_label(item):
    return item['kind'] + (' Q' + str(item['q']) if item['q'] else ' X')


def mc_context(st):
    item = state('MC', st)
    if item['q']:
        item['start'] = active_month_anchor(st) + timedelta(weeks=item['q'] - 1)
    else:
        anchor = active_month_anchor(st)
        # A fifth Monday belongs to MC X of its own month.
        item['start'] = anchor + timedelta(weeks=4)
    item['end'] = min(item['start'] + timedelta(days=7), next_month_anchor(active_month_anchor(st)))
    return item


def context_sentence(item, parent):
    name = '(' + cycle_label(item) + ')'
    status = window_status(item)
    if status == 'primary':
        return f'چرخهٔ {name} از نظر SXn مهم است؛ کاندید تشکیل سقف یا کف {parent} است.'
    return f'چرخهٔ {name} از نظر SXn مهم نیست؛ در این نقشه کاندید تشکیل سقف و کف {parent} نیست.'


def roadmap_caption(mode, day):
    def date_range(start, end, include_time=False):
        fmt = '%d %b %Y %H:%M' if include_time else '%d %b %Y'
        return start.strftime(fmt) + ' – ' + end.strftime(fmt)

    if mode == 'monthly':
        start = monthly_report_anchor(day)
        title = 'High Low Month'
        period = date_range(start, next_month_anchor(start))
    elif mode == 'weekly':
        sunday = day + timedelta(days=(6-day.weekday()) % 7)
        start = at(sunday)
        q = quarters(start)['MC']
        title = f"MC {'Q'+str(q) if q else 'X'} Week"
        end = min(start + timedelta(days=7), next_month_anchor(active_month_anchor(start)))
        period = date_range(start, end)
    else:
        title = day.strftime('%A')
        period = date_range(at(day-timedelta(days=1)), at(day), include_time=True)
    return f'<b>{title}</b> ({period})\n\nNew York time\n<b>FLSTrade</b>'


class Canvas:
    def __init__(self, height):
        from PIL import Image,ImageDraw,ImageFont,ImageFilter
        self.ImageFont=ImageFont
        self.w,self.h=2800,height
        self.im=Image.new('RGBA',(self.w,height),'#F8FCFD')
        gl=Image.new('RGBA',self.im.size);g=ImageDraw.Draw(gl)
        g.ellipse((-200,-200,800,800),fill=(64,185,211,85))
        g.ellipse((2050,height-800,3000,height+250),fill=(22,173,131,80))
        self.im=Image.alpha_composite(self.im,gl.filter(ImageFilter.GaussianBlur(120)))
        panel=Image.new('RGBA',self.im.size)
        ImageDraw.Draw(panel).rounded_rectangle((40,35,2760,height-35),65,fill=(255,255,255,150),outline='white',width=4)
        self.im=Image.alpha_composite(self.im,panel);self.d=ImageDraw.Draw(self.im)
        self.font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        self.bold='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
        if not Path(self.font).exists():
            raise SystemExit('Install DejaVu fonts before rendering.')

    def text(self,x,y,t,size=25,color=NAVY,bold=False,center=False):
        self.d.text((x,y),t,font=self.ImageFont.truetype(self.bold if bold else self.font,size),fill=color,anchor='ma' if center else 'la')

    def arrow(self,points):
        self.d.line(points,fill=LINE,width=4,joint='curve')
        x,y=points[-1];self.d.polygon([(x,y),(x-14,y-8),(x-14,y+8)],fill=LINE)

    def circle(self,x,y,r,item,title=None,extra=None):
        q=item['q'];col=COLORS[q]
        self.d.ellipse((x-r+6,y-r+10,x+r+6,y+r+10),fill='#DFEAEE')
        self.d.ellipse((x-r,y-r,x+r,y+r),fill='#F8FCFD',outline='white',width=8)
        # Only the quarter's own S3/S6/S9 class gets an importance arc.
        status = window_status(item)
        item = dict(item, next_only=False)
        if status:
            self.d.arc((x-r+10,y-r+10,x+r-10,y+r-10),275,440,fill=col,width=4)
        # All rows constrained to the safe inner rectangle of the circle.
        title=title or f"{item['kind']} Q{q}" if q else title or f"{item['kind']} X"
        label=item['s'] if status else 'CONTEXT'
        start=item['start'];hours={'MC':168,'WC':24,'DC':6,'3M':0}[item['kind']]
        if r>220:
            lines=[(title,34,col,True),(label,52,col,True),
                   (f"SSMT {item['kind']}" if status else 'TIME CONTEXT',24,NAVY,True),
                   (pair(q) if status else (extra or ''),21,NAVY,False),
                   (fmt(start),22,NAVY,False),(fmt(item.get('end',start+timedelta(hours=hours))),22,NAVY,False)]
            offsets=[-143,-87,-12,40,85,130,163]
        else:
            lines=[(title,31,col,True),(label,34,col,True),
                   (f"SSMT {item['kind']}" if status else ('90m CONTEXT' if item['kind']=='DC' else 'WC CONTEXT'),20,NAVY,True),
                   (pair(q) if status else '',16,NAVY,False),
                   (fmt(start),18,NAVY,False),(fmt(item.get('end',start+timedelta(hours=hours))),18,NAVY,False)]
            offsets=[-110,-64,-15,24,58,88,115]
        lines = [line for line in lines
                 if line[0] not in ('S3', 'S6', 'S9') and ' = ' not in line[0]]
        offsets = ([-105, -35, 15, 75, 110] if r > 220
                   else [-85, -25, 15, 65, 95])
        if not status:
            offsets = ([-120, -70, -10, 30, 85, 120] if r > 220
                       else [-100, -55, -5, 30, 75, 105])
        for (t,s,c,b),off in zip(lines,offsets):
            # Fit line to circle chord at its lowest glyph edge, with margin.
            import math
            available=2*math.sqrt(max(0,(r-20)**2-max(abs(off),abs(off+s))**2))-20
            font=self.ImageFont.truetype(self.bold if b else self.font,s)
            while self.d.textbbox((0,0),t,font=font)[2] > available and s>10:
                s-=1;font=self.ImageFont.truetype(self.bold if b else self.font,s)
            self.text(x,y+off,t,s,c,b,True)

    def card(self,x,y,w,lines,q):
        import re
        lines = [re.sub(r' / S[369](?= /|$)', '', line)
                 for line in lines if ' = ' not in line]
        h=168;col=COLORS[q]
        self.d.rounded_rectangle((x+5,y+8,x+w+5,y+h+8),24,fill='#DFEAEE')
        self.d.rounded_rectangle((x,y,x+w,y+h),24,fill='#F9FCFD',outline=col,width=2)
        for i,t in enumerate(lines):
            self.text(x+24,y+18+i*36,t,28 if i==0 else 21,col if i==0 else NAVY,i<2)

    def header(self,title,subtitle):
        self.text(100,78,'FLS.TRADE',30,bold=True)
        self.text(100,135,title,45,bold=True)
        self.text(100,201,subtitle,23,MUTED)

    def save(self,path):
        for x,q in zip([100,360,600,880],[1,2,3,4]):
            self.text(x,self.h-115,f'Q{q} '+['','GRAY','RED','GREEN','BLUE'][q],22,COLORS[q],True)
        self.text(1410,self.h-115,'Timing model only. SSMT requires price confirmation.',21,MUTED)
        # Telegram photo constraints; keep full-size readable output as well.
        self.im.convert('RGB').save(path)


def daily(day,path):
    root,rows=day_data(day)
    heights=[max(350,len(x['hits'])*185+60) for x in rows]
    height=max(1760,350+sum(heights)+160)
    c=Canvas(height);c.header(day.strftime('%a %d %b %Y').upper()+' / WC ROADMAP',fmt(root['start'])+' → '+fmt(at(day))+' | NEW YORK | WC → DC → 90m')
    c.circle(350,(350+height-160)//2,245,root,title=day.strftime('%a')+f" | WC {'Q'+str(root['q']) if root['q'] else 'X'}")
    c.text(1240,278,'IMPORTANT 90m / SXn',24,bold=True)
    y=350
    for item,rh in zip(rows,heights):
        cy=y+rh/2;c.arrow([(595,(350+height-160)//2),(660,(350+height-160)//2),(660,cy),(752,cy)])
        c.circle(920,cy,168,item)
        for i,hit in enumerate(item['hits']):
            sy=cy-84 if len(item['hits']) == 1 else cy-len(item['hits'])*185/2+i*185
            st=hit['start'];en=st+timedelta(minutes=90);ne=en+timedelta(minutes=90);q=hit['q'];nq=q%4+1
            nd=quarters(en)['DC']
            c.arrow([(1088,cy),(1240,cy)] if len(item['hits']) == 1 else [(1088,cy),(1170,cy),(1170,sy+80),(1240,sy+80)])
            label=f"90m Q{q} / {hit['s']}"+(' / PREV DAY' if hit.get('carry_in') else '')
            prev=f'Q{q-1}' if q>1 else 'prev Q4'
            c.card(1240,sy,1440,[label,f'SSMT 90m ({prev}~Q{q})',fmt(st)+' – '+en.strftime('%H:%M')],q)
        if not item['hits']:
            c.text(1250,cy,'No primary S3 / S6 / S9 in this DC.',25,MUTED)
        y+=rh
    c.save(path)


def weekly(day,path):
    # Upcoming Sunday following the report date; Saturday report -> next day.
    sunday=day+timedelta(days=(6-day.weekday())%7)
    start=at(sunday)
    # MC and WC share the Sunday 18:00 weekly boundary.
    mc_nodes=[];groups=[];prev=state('WC',start-timedelta(days=3)) # prior Thu 18, Friday X
    for i in range(5):
        st=start+timedelta(days=i);w=state('WC',st)
        w['next_only']=False
        if window_status(w):
            _,dcs=day_data(st.date()+timedelta(days=1))
            chosen=[x for x in dcs if window_status(x)]
            groups.append((w,chosen))
        prev=w
    contexts=[state('MC',start)]
    root=mc_context(start)
    h=max(1500,600+sum(max(350,len(dcs)*210+60) for _,dcs in groups))
    c=Canvas(h);c.header('WEEKLY ROADMAP / '+start.strftime('%d %b %Y').upper(),fmt(start)+' → '+fmt(start+timedelta(days=5))+' | NEW YORK | MC → WC → DC')
    c.circle(350,h//2,245,root,title=f"MC Q{root['q']}" if root['q'] else 'MC X')
    if not groups:
        c.text(800,650,'No S3 / S6 / S9 WC this week.',32)
    y=380
    for w,dcs in groups:
        rh=max(350,len(dcs)*210+60);cy=y+rh/2
        c.arrow([(595,h//2),(660,h//2),(660,cy),(752,cy)])
        title=(w['start'].date()+timedelta(days=1)).strftime('%a')+f" | WC Q{w['q']}"
        c.circle(920,cy,168,w,title=title)
        for i,dc in enumerate(dcs):
            sy=cy-84 if len(dcs) == 1 else cy-len(dcs)*210/2+i*210;st=dc['start'];en=st+timedelta(hours=6);ne=en+timedelta(hours=6);q=dc['q'];nq=q%4+1
            c.arrow([(1088,cy),(1240,cy)] if len(dcs) == 1 else [(1088,cy),(1170,cy),(1170,sy+80),(1240,sy+80)])
            prevq=f'Q{q-1}' if q>1 else 'prev Q4'
            c.card(1240,sy,1440,[f"DC Q{q} / {dc['s']}",f'SSMT DC ({prevq}~Q{q})',fmt(st)+' – '+en.strftime('%H:%M')],q)
        y+=rh
    c.save(path)



def monthly(day,path):
    anchor=monthly_report_anchor(day)
    groups=[]
    for mq in range(1,5):
        ms=anchor+timedelta(weeks=mq-1)
        mc=state('MC',ms)
        mc['end']=min(ms+timedelta(days=7),next_month_anchor(anchor))
        wc_hits=[]
        week_start=ms.date()
        prev=None
        for i in range(7):
            ws=at(week_start+timedelta(days=i));wc=state('WC',ws)
            if ws>=mc['end']:
                continue
            if ws.weekday() in (4,5):
                continue
            if wc['s']:
                wc_hits.append(wc)
            prev=wc
        groups.append((mc,wc_hits))
    root=state('3M',anchor)
    quarter_start=date(anchor.year,3*((anchor.month-1)//3)+1,1)
    root['start']=at(quarter_start,0)
    endmonth=quarter_start.month+3
    root['end']=at(date(quarter_start.year+(endmonth>12),(endmonth-1)%12+1,1),0)
    heights=[max(355,len(hits)*205+60) for _,hits in groups]
    height=570+sum(heights)
    c=Canvas(height)
    c.header('MONTHLY ROADMAP / '+mc_month(anchor).strftime('%B %Y').upper(),fmt(anchor)+' → '+fmt(next_month_anchor(anchor))+' | NEW YORK | 3M → MC → IMPORTANT WC')
    c.circle(350,height//2,245,root,title=f"Yearly / 3M Q{root['q']}")
    y=370
    for (mc,hits),rh in zip(groups,heights):
        cy=y+rh/2
        c.arrow([(595,height//2),(660,height//2),(660,cy),(752,cy)])
        c.circle(920,cy,168,mc)
        if not hits:
            c.text(1250,cy,'No primary S3 / S6 / S9 WC in this MC week.',25,MUTED)
        for i,wc in enumerate(hits):
            sy=cy-84 if len(hits) == 1 else cy-len(hits)*205/2+i*205
            st=wc['start'];en=st+timedelta(days=1);ne=en+timedelta(days=1);q=wc['q'];nq=q+1 if q<4 else 0
            dayname=(st.date()+timedelta(days=1)).strftime('%a')
            c.arrow([(1088,cy),(1240,cy)] if len(hits) == 1 else [(1088,cy),(1170,cy),(1170,sy+80),(1240,sy+80)])
            left=f'Q{q-1}' if q>1 else 'prev X'
            c.card(1240,sy,1440,[f"{dayname} / WC Q{q} / {wc['s']}",f'SSMT WC ({left}~Q{q})',fmt(st)+' – '+fmt(en)],q)
        y+=rh
    c.save(path)

def send(path,caption):
    import requests
    token=os.environ.get('TELEGRAM_BOT_TOKEN');chat=os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat:
        raise SystemExit('Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.')
    try:
        destination=requests.get(f'https://api.telegram.org/bot{token}/getChat',params={'chat_id':chat},timeout=(15,30))
        target=destination.json()
        if destination.status_code!=200 or not target.get('ok'):
            raise SystemExit('Telegram destination lookup failed; no photo sent.')
        target=target['result']
        if target.get('id') != -1003705572727 or target.get('type') != 'channel':
            raise SystemExit('TELEGRAM_CHAT_ID does not resolve to the configured FLS channel; no photo sent.')
        with open(path,'rb') as photo:
            response=requests.post(f'https://api.telegram.org/bot{token}/sendPhoto',data={'chat_id':chat,'caption':caption,'parse_mode':'HTML'},files={'photo':photo},timeout=(15,90))
        if response.status_code!=200:
            raise SystemExit(f'Telegram rejected photo (HTTP {response.status_code}). Check channel and permissions.')
        payload=response.json()
        if not payload.get('ok'):
            raise SystemExit('Telegram did not confirm delivery.')
        message=payload.get('result',{})
        if message.get('chat',{}).get('id') != target['id'] or not message.get('message_id'):
            raise SystemExit('Telegram response did not verify the intended channel and message.')
        from html import unescape
        import re
        visible_caption = unescape(re.sub(r'</?b>', '', caption))
        if not message.get('photo') or message.get('caption') != visible_caption:
            raise SystemExit('Telegram did not confirm the image and full caption together.')
        print(f"Verified Telegram channel: {target['id']}; message_id: {message['message_id']}")
    except requests.RequestException as error:
        raise SystemExit(f'Telegram connection error: {type(error).__name__}. Check the channel before retrying.') from None
    print('Photo delivered successfully.')
    return {'chat_id': target['id'], 'message_id': message['message_id']}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=['auto','daily','weekly','monthly'],default='auto');parser.add_argument('--date');parser.add_argument('--send',action='store_true');parser.add_argument('--output-dir',default='output');args=parser.parse_args()
    day=date.fromisoformat(args.date) if args.date else datetime.now(TEHRAN).date()
    mode=('weekly' if day.weekday()==5 else 'daily') if args.mode=='auto' else args.mode
    if mode=='daily' and day.weekday()>=5:
        print('Weekend: no regular futures trading day; no daily photo sent.');return
    out=Path(args.output_dir);out.mkdir(parents=True,exist_ok=True);path=out/f'FLS_{mode}_{day.isoformat()}.png'
    {'weekly':weekly,'daily':daily,'monthly':monthly}[mode](day,path)
    print('Generated:',path)
    if args.send:
        from delivery import deliver
        deliver(path,roadmap_caption(mode,day),send)

if __name__=='__main__':main()





