"""Private FLS clock reports; all candidate selection uses roadmap's SXn core."""
import argparse
import math
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter
from roadmap import at, day_data, state, window_status, TEHRAN
from delivery import deliver

PRIVATE_CHAT_ID = 6720379538
PALETTE = {0:'#566077', 1:'#AAB4C8', 2:'#FF617A', 3:'#45D4AF', 4:'#75AEFF'}
SESSIONS = ['ASIA', 'LONDON', 'NY AM', 'NY PM']
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


def report_specs(day):
    """Tehran calendar day identifies the NY trading day ending that date."""
    _, rows = day_data(day)
    closed = day.weekday() >= 5
    daily = []
    for row, name in zip(rows, SESSIONS):
        daily.append(dict(row, name=name, end=row['start']+timedelta(hours=6),
                          selected=not closed and bool(window_status(row))))
    specs = [dict(key='daily', title='DAILY HIGH / LOW', day=day, segments=daily,
                  closed=closed, scope='DC', subtitle='Potential high or low of the day')]
    for dc in (2, 3):
        parent = rows[dc-1]
        segments = []
        for q in range(1,5):
            start = parent['start'] + timedelta(minutes=90*(q-1))
            item = state('90m', start, q)
            segments.append(dict(item, name=f'90m Q{q}', end=start+timedelta(minutes=90),
                                 selected=not closed and bool(window_status(item))))
        specs.append(dict(key=f'dc{dc}', title=f'DC Q{dc} HIGH / LOW', day=day,
                          segments=segments, closed=closed, scope='90m',
                          subtitle=f'Potential high or low of {SESSIONS[dc-1]}'))
    if day.weekday() == 6:
        segments = []
        for i in range(5):
            start = at(day + timedelta(days=i))
            item = state('WC', start)
            name = ['MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY'][i]
            segments.append(dict(item, name=name, end=start+timedelta(days=1),
                                 selected=bool(window_status(item))))
        specs.append(dict(key='weekly', title='WEEKLY HIGH / LOW', day=day+timedelta(days=1),
                          segments=segments, closed=False, scope='WC',
                          subtitle='Potential high or low of the upcoming week'))
    return specs


def render(spec, path):
    w,h = 1400,1700
    im = Image.new('RGB',(w,h),'#06081B')
    d = ImageDraw.Draw(im)
    # Subtle radial navy / violet background.
    for y in range(h):
        t = max(0,1-abs(y-750)/1000)
        d.line((0,y,w,y),fill=(6+int(t*7),8+int(t*5),27+int(t*17)))
    def text(x,y,label,size=26,color='#F4F5FF',bold=False,center=True,maxwidth=None):
        f=ImageFont.truetype(BOLD if bold else FONT,size)
        while maxwidth and d.textlength(label,font=f)>maxwidth and size>12:
            size-=1;f=ImageFont.truetype(BOLD if bold else FONT,size)
        d.text((x,y),label,font=f,fill=color,anchor='mm' if center else 'lm')
    text(80,85,'FLS.TRADE',33,bold=True,center=False)
    # Right aligned badge.
    d.rectangle((1060,65,1390,110),fill='#10102A')
    text(1220,86,'PRIVATE OUTLOOK',18,color='#9B9CC6')
    text(700,200,spec['day'].strftime('%A  /  %d %B %Y').upper(),23,color='#B1A9EB')
    text(700,260,spec['title'],38,bold=True)
    text(700,315,spec['subtitle'],24,color='#939AB4')
    cx,cy=700,915
    inner,outer=350,455
    n=len(spec['segments'])
    def xy(radius,angle):
        a=math.radians(angle)
        return cx+radius*math.cos(a),cy+radius*math.sin(a)
    # Outer dial with five-minute-style ticks, label boundaries on four-quarter clocks.
    d.ellipse((cx-515,cy-515,cx+515,cy+515),outline='#292B48',width=2)
    for i in range(80):
        a=-90+i*4.5
        d.line([xy(492 if i%5 else 480,a),xy(506,a)],fill='#4D4D6B' if i%5==0 else '#25273E',width=3 if i%5==0 else 2)
    glow=Image.new('RGBA',im.size)
    gd=ImageDraw.Draw(glow)
    def wedge(draw,r1,r2,a,b,fill,outline=None):
        points=[xy(r2,a+(b-a)*j/100) for j in range(101)]
        points += [xy(r1,b-(b-a)*j/100) for j in range(101)]
        draw.polygon(points,fill=fill)
        if outline: draw.line(points+[points[0]],fill=outline,width=2)
    for i,item in enumerate(spec['segments']):
        a,b=-90+360*i/n+1,-90+360*(i+1)/n-1
        if item['selected']:
            wedge(gd,inner-8,outer+8,a,b,PALETTE[item['q']])
    im=Image.alpha_composite(im.convert('RGBA'),glow.filter(ImageFilter.GaussianBlur(22)))
    d=ImageDraw.Draw(im)
    for i,item in enumerate(spec['segments']):
        a,b=-90+360*i/n+1,-90+360*(i+1)/n-1
        col=PALETTE[item['q']] if item['selected'] else '#191B34'
        wedge(d,inner,outer,a,b,col,'#383952' if item['selected'] else '#2A2A44')
        x,y=xy((inner+outer)/2,(a+b)/2)
        text(x,y,item['name'],20,color='#08152C' if item['selected'] else '#71728D',bold=True,maxwidth=190)
        if n==4:
            start=item['start'].strftime('%H:%M')
            x,y=xy(550,-90+i*90)
            text(x,y,start,22,color='#A7A7C1')
    d.ellipse((cx-325,cy-325,cx+325,cy+325),fill='#11132D',outline='#30304C',width=2)
    hits=[s for s in spec['segments'] if s['selected']]
    text(cx,cy-150,spec['scope']+' CYCLE',19,color='#9795C6')
    if hits:
        names=[s['name'] for s in hits]
        for i,name in enumerate(names):
            text(cx,cy-70+i*60,name,52 if len(names)<3 else 39,bold=True,maxwidth=570)
        base=cy-70+len(names)*60+30
        for i,item in enumerate(hits):
            label=item['start'].strftime('%H:%M')+' - '+item['end'].strftime('%H:%M')
            if spec['scope']=='WC':
                label=item['start'].strftime('%d %b %H:%M')+' - '+item['end'].strftime('%d %b %H:%M')
            text(cx,base+i*35,label,22,color='#C5C8E2',maxwidth=570)
        text(cx,base+len(hits)*35+30,'NEW YORK TIME',17,color='#777E9D')
    else:
        text(cx,cy-15,'MARKET CLOSED' if spec['closed'] else 'NO SXn WINDOW',36,bold=True,maxwidth=570)
        text(cx,cy+45,'No highlighted candidates',23,color='#8F94B2')
    text(700,1515,'SXn timing candidates  /  Price confirmation required',23,color='#858DAE')
    text(700,1560,'Q1 GRAY    /    Q2 RED    /    Q3 GREEN    /    Q4 BLUE',19,color='#6D7595')
    text(80,1620,'FLS.TRADE',22,color='#737D9B',center=False)
    text(1100,1620,'NEW YORK TIME',18,color='#737D9B')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    im.convert('RGB').save(path)


def send_private(path, caption):
    import requests
    token=os.environ.get('TELEGRAM_BOT_TOKEN')
    if not token:
        raise SystemExit('Missing Telegram bot credentials.')
    try:
        base=f'https://api.telegram.org/bot{token}'
        result=requests.get(base+'/getChat',params={'chat_id':PRIVATE_CHAT_ID},timeout=(15,30)).json()
        chat=result.get('result',{})
        if not result.get('ok') or chat.get('id')!=PRIVATE_CHAT_ID or chat.get('type')!='private':
            raise SystemExit('Private Telegram destination not verified. Start the roadmap bot first.')
        with open(path,'rb') as photo:
            result=requests.post(base+'/sendPhoto',data={'chat_id':PRIVATE_CHAT_ID,'caption':caption},
                                 files={'photo':photo},timeout=(15,90)).json()
        msg=result.get('result',{})
        if (not result.get('ok') or msg.get('chat',{}).get('id')!=PRIVATE_CHAT_ID
                or not msg.get('message_id') or not msg.get('photo') or msg.get('caption')!=caption):
            raise SystemExit('Private photo delivery was not confirmed.')
        return {'chat_id':PRIVATE_CHAT_ID,'message_id':msg['message_id']}
    except (requests.RequestException, ValueError):
        raise SystemExit('Private Telegram request failed; delivery is unconfirmed.') from None


def scheduled_date(now):
    # Recover the date of the nominal UTC 02:30 run, including its 02:45 retry.
    nominal=now.astimezone(timezone.utc).replace(hour=2,minute=30,second=0,microsecond=0)
    if nominal>now:
        nominal-=timedelta(days=1)
    return nominal.astimezone(TEHRAN).date()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date');p.add_argument('--send',action='store_true')
    p.add_argument('--scheduled',action='store_true');p.add_argument('--output-dir',default='output')
    args=p.parse_args()
    day=(date.fromisoformat(args.date) if args.date else
         scheduled_date(datetime.now(timezone.utc)) if args.scheduled else datetime.now(TEHRAN).date())
    failures=[]
    for spec in report_specs(day):
        path=Path(args.output_dir)/f"FLS_private_{spec['key']}_{day.isoformat()}.png"
        render(spec,path)
        print('Generated:',path)
        if args.send:
            caption=(f"FLS.TRADE | {spec['title']} | {spec['day'].isoformat()}\n"
                     'کاندیدهای زمانی سقف یا کف بر اساس SXn؛ نیازمند تأیید قیمت. ساعت‌های تصویر: نیویورک.')
            try:
                deliver(path,caption,send_private,expected_chat_id=PRIVATE_CHAT_ID)
            except SystemExit as error:
                failures.append(f"{spec['key']}: {error}")
    if failures:
        raise SystemExit('\n'.join(failures))


if __name__=='__main__':
    main()
