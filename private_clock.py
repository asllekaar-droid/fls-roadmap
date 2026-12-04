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
PALETTE = {0:'#566077', 1:'#AAB4C8', 2:'#FF263F', 3:'#45D4AF', 4:'#75AEFF'}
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
    """Reference-matched portrait dial; geometry and labels remain data-driven."""
    w,h=1420,1776
    im=Image.new('RGBA',(w,h))
    pixels=im.load()
    # Violet illumination from above, navy illumination at the lower corners.
    for y in range(h):
        for x in range(w):
            top=math.exp(-(((x-700)/420)**2+((y+20)/340)**2))
            edge=math.exp(-(((x-1440)/700)**2+((y-1650)/500)**2))
            glow_left=math.exp(-(((x+140)/720)**2+((y-1250)/850)**2))
            glow_mid=0.32*math.exp(-(((x-500)/850)**2+((y-1050)/1000)**2))
            factor=min(1,glow_left+glow_mid)
            stops=[(16,24,32),(53,75,96),(115,148,172),(184,208,222),(240,245,247)]
            z=min(3.999,factor*4)
            lo=int(z);mix=z-lo
            pixels[x,y]=tuple(round(a*(1-mix)+b*mix) for a,b in zip(stops[lo],stops[lo+1]))+(255,)
    d=ImageDraw.Draw(im)
    mono='/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
    mono_bold='/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
    def text(x,y,label,size=25,color='#F0F5F7',bold=False,font=None,maxwidth=None):
        if (x-710)**2+(y-992)**2 < 340**2: color='#17324D'
        f=ImageFont.truetype(font or (BOLD if bold else FONT),size)
        while maxwidth and d.textlength(label,font=f)>maxwidth and size>12:
            size-=1;f=ImageFont.truetype(font or (BOLD if bold else FONT),size)
        d.text((x,y),label,font=f,fill=color,anchor='mm')
    def spaced(x,y,label,size=18,color='#B8D0DE',spacing=5):
        if (x-710)**2+(y-992)**2 < 340**2 or (x==1170 and y==101): color='#17324D'
        if x==1170 and y==101: color='#0B2235'
        f=ImageFont.truetype(mono_bold if x==1170 and y==101 else mono,size)
        widths=[d.textlength(ch,font=f) for ch in label]
        cursor=x-(sum(widths)+spacing*(len(label)-1))/2
        for ch,width in zip(label,widths):
            d.text((cursor,y),ch,font=f,fill=color,anchor='lm');cursor+=width+spacing
    # Small brand mark and rounded report badge match the reference layout.
    logo_path=Path(__file__).resolve().parent/'assets'/'fls_logo.png'
    with Image.open(logo_path) as original_logo:
        # Display only the circular emblem; preserve its interior unchanged.
        logo=original_logo.convert('RGBA').crop((221,130,1046,955))
        mask=Image.new('L',logo.size,0)
        ImageDraw.Draw(mask).ellipse((0,0,824,824),fill=255)
        logo.putalpha(mask)
        logo.thumbnail((132,132),Image.Resampling.LANCZOS)
    im.alpha_composite(logo,(72,34))
    d=ImageDraw.Draw(im)
    text(334,99,'FLS.TRADE',31,bold=True)
    d.rounded_rectangle((1002,72,1340,130),29,fill='#7394AC',outline='#7394AC',width=2)
    badge={'daily':'DAILY H/L FORECAST','weekly':'WEEKLY H/L FORECAST'}.get(spec['key'],f"{spec['title'].split(' HIGH')[0]} H/L")
    spaced(1170,101,badge,15,spacing=2)
    spaced(710,215,spec['day'].strftime('%A · %d %B %Y').upper(),19,spacing=6)
    subtitle={'daily':'The high or low of the day forms in',
              'weekly':'The high or low of the week forms in'}.get(spec['key'],
              f"The high or low of {spec['title'].split(' HIGH')[0]} forms in")
    parts=subtitle.partition('high or low')
    fonts=[ImageFont.truetype(FONT,33),ImageFont.truetype(BOLD,33),ImageFont.truetype(FONT,33)]
    widths=[f.getlength(part) for f,part in zip(fonts,parts)]
    cursor=710-sum(widths)/2
    for part,f,width in zip(parts,fonts,widths):
        d.text((cursor,274),part,font=f,fill='#F0F5F7' if part=='high or low' else '#B8D0DE',anchor='lm')
        cursor+=width
    cx,cy=710,992
    inner,outer=366,468
    def xy(radius,angle):
        a=math.radians(angle)
        return cx+radius*math.cos(a),cy+radius*math.sin(a)
    def wedge(draw,r1,r2,a,b,fill):
        points=[xy(r2,a+(b-a)*j/120) for j in range(121)]
        points += [xy(r1,b-(b-a)*j/120) for j in range(121)]
        draw.polygon(points,fill=fill)
    def rgb(col):
        return tuple(int(col[i:i+2],16) for i in (1,3,5))
    n=len(spec['segments'])
    context_background=im.copy()
    glow=Image.new('RGBA',im.size);gd=ImageDraw.Draw(glow)
    for i,item in enumerate(spec['segments']):
        if item['selected']:
            wedge(gd,inner-4,outer+5,-90+i*360/n+1,-90+(i+1)*360/n-1,PALETTE[item['q']])
    im=Image.alpha_composite(im,glow.filter(ImageFilter.GaussianBlur(27)))
    im=Image.alpha_composite(im,glow.filter(ImageFilter.GaussianBlur(12)))
    d=ImageDraw.Draw(im)
    # Fine concentric rings and radial gradations give the dial its glass depth.
    for r in (350,366,470,538,588):
        d.ellipse((cx-r,cy-r,cx+r,cy+r),outline='#7394AC' if r in (350,588) else '#536F85',width=2)
    for i in range(96):
        a=-90+i*360/96
        major=i%12==0
        d.line([xy(546 if major else 566,a),xy(578,a)],fill='#D0DEE7' if major else '#7394AC',width=3 if major else 2)
    for i,item in enumerate(spec['segments']):
        a,b=-90+i*360/n+1,-90+(i+1)*360/n-1
        wedge(d,inner-2,outer+2,a,b,'#7394AC')
        for j in range(52):
            t=j/51
            if item['selected']:
                base=rgb(PALETTE[item['q']]);mix=0.0
                col=tuple(int(v*(1-mix)+255*mix) for v in base)+(255,)
            else:
                col=(int(158+5*t),int(179+5*t),int(192+5*t),255)
            wedge(d,inner+j*102/52,inner+(j+1)*102/52,a,b,col)
        if not item['selected']:
            context_mask=Image.new('L',im.size,0)
            wedge(ImageDraw.Draw(context_mask),inner+1,outer-1,a,b,255)
            context_tint=Image.blend(context_background,Image.new('RGBA',im.size,'#B8D0DE'),0.15)
            im=Image.composite(context_tint,im,context_mask)
            d=ImageDraw.Draw(im)
        # Character-by-character tangent placement follows the sector's arc.
        label=item['name'].upper()
        f=ImageFont.truetype(mono_bold,19)
        widths=[f.getlength(ch)+5 for ch in label]
        mid=(a+b)/2
        reverse=math.sin(math.radians(mid))>0
        sign=-1 if reverse else 1
        cursor=mid-sign*math.degrees(sum(widths)/2/416)
        for ch,width in zip(label,widths):
            angle=cursor+sign*math.degrees(width/2/416)
            layer=Image.new('RGBA',(90,90));ld=ImageDraw.Draw(layer)
            ld.text((45,45),ch,font=f,fill='#182342' if item['selected'] else '#637D90',anchor='mm')
            rotation=-(angle+90)+(180 if reverse else 0)
            layer=layer.rotate(rotation,resample=Image.Resampling.BICUBIC,expand=True)
            x,y=xy(416,angle)
            im.alpha_composite(layer,(round(x-layer.width/2),round(y-layer.height/2)))
            cursor+=sign*math.degrees(width/416)
        d=ImageDraw.Draw(im)
    # Hour marks include each quarter midpoint, as in the reference.
    if n==4:
        for i in range(8):
            minutes=int((spec['segments'][-1]['end']-spec['segments'][0]['start']).total_seconds()/60)
            stamp=spec['segments'][0]['start']+timedelta(minutes=minutes*i/8)
            label=stamp.strftime('%H') if minutes==1440 else stamp.strftime('%H:%M')
            x,y=xy(511,-90+i*45)
            text(x,y,label,16,color=('#17324D' if sum(im.getpixel((int(x),int(y)))[:3])/3>135 else '#F0F5F7'),bold=True,font=mono)
    # Center disc with a restrained radial highlight.
    for r in range(340,0,-1):
        t=1-r/340
        col=(int(145+15*t),int(174+15*t),int(194+15*t),255)
        d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=col)
    d.ellipse((cx-340,cy-340,cx+340,cy+340),outline='#7394AC',width=2)
    hits=[s for s in spec['segments'] if s['selected']]
    if hits:
        single=len(hits)==1
        badge_label='Q'+str(hits[0]['q']) if single else '  /  '.join('Q'+str(s['q']) for s in hits)
        badge_y=cy-135 if single else cy-175
        bw=max(78,40+len(badge_label)*15)
        badgeglow=Image.new('RGBA',im.size);bd=ImageDraw.Draw(badgeglow)
        bd.rounded_rectangle((cx-bw/2,badge_y-29,cx+bw/2,badge_y+29),12,fill='#497DFF')
        im=Image.alpha_composite(im,badgeglow.filter(ImageFilter.GaussianBlur(16)));d=ImageDraw.Draw(im)
        d.rounded_rectangle((cx-bw/2,badge_y-27,cx+bw/2,badge_y+27),11,fill=PALETTE[hits[0]['q']])
        text(cx,badge_y,badge_label,25,color='#101A37',bold=True,font=mono)
        names_y=cy-17 if single else cy-80
        for i,item in enumerate(hits):
            text(cx,names_y+i*64,item['name'],125 if single else 57,bold=True,maxwidth=600)
        base=cy+98 if single else names_y+len(hits)*64+42
        for i,item in enumerate(hits):
            fmt='%d %b %H:%M' if spec['scope']=='WC' else '%H:%M'
            label=item['start'].strftime(fmt)+' - '+item['end'].strftime(fmt)
            text(cx,base+i*38,label,21 if single and spec['scope']!='WC' else 14,bold=True,font=mono,maxwidth=590)
        spaced(cx,base+len(hits)*38+15,'NEW YORK TIME',13,spacing=5)
    else:
        text(cx,cy-20,'MARKET CLOSED' if spec['closed'] else 'NO SXn WINDOW',43,bold=True,maxwidth=590)
        spaced(cx,cy+55,'NEW YORK TIME',13,spacing=4)
    # A luminous point marks the beginning of every highlighted sector.
    for i,item in enumerate(spec['segments']):
        if item['selected']:
            x,y=xy(outer,-90+i*360/n)
            dot=Image.new('RGBA',im.size);dd=ImageDraw.Draw(dot)
            dd.ellipse((x-13,y-13,x+13,y+13),fill=PALETTE[item['q']])
            im=Image.alpha_composite(im,dot.filter(ImageFilter.GaussianBlur(9)));d=ImageDraw.Draw(im)
            d.ellipse((x-7,y-7,x+7,y+7),fill='#DCEBFF',outline=PALETTE[item['q']],width=3)
    spaced(234,1705,'Markets run on a clock.',13,color='#354B60',spacing=1)
    spaced(1160,1705,'FLS.TRADE · PRIVATE',13,color='#B8D0DE',spacing=2)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    im.convert('RGB').save(path)


def clock_caption(spec):
    hits=[s for s in spec['segments'] if s['selected']]
    qs={s['q'] for s in hits}
    model='AMDX' if qs=={2} else 'XAMD' if qs in ({3},{1,4}) else 'No model'
    scope='Week' if spec['key']=='weekly' else 'Day' if spec['key']=='daily' else spec['title'].split(' HIGH')[0]
    names=' - '.join(s['name'] if spec['scope']=='90m' else f"Q{s['q']} {s['name'].title() if spec['scope']=='WC' else s['name']}" for s in hits)
    model_scope = 'DC' if spec['scope'] == '90m' else scope
    if not names:
        names='Market closed' if spec['closed'] else 'No SXn window'
    weekday = spec['day'].strftime('%A') if spec['key'] == 'daily' else ''
    day_suffix = f' ( {weekday} )' if weekday else ''
    return f'• <b>High / Low {scope}{day_suffix}</b>\n{names}\n\n• <b>{model_scope}</b> : {model}\n\n<b>FLSTrade</b>'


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
            result=requests.post(base+'/sendPhoto',data={'chat_id':PRIVATE_CHAT_ID,'caption':caption,'parse_mode':'HTML'},
                                 files={'photo':photo},timeout=(15,90)).json()
        msg=result.get('result',{})
        import html
        expected=html.unescape(caption.replace('<b>','').replace('</b>',''))
        if (not result.get('ok') or msg.get('chat',{}).get('id')!=PRIVATE_CHAT_ID
                or not msg.get('message_id') or not msg.get('photo') or msg.get('caption')!=expected):
            raise SystemExit('Private photo delivery was not confirmed.')
        return {'chat_id':PRIVATE_CHAT_ID,'message_id':msg['message_id']}
    except (requests.RequestException, ValueError):
        raise SystemExit('Private Telegram request failed; delivery is unconfirmed.') from None



def x_caption(spec):
    """Plain English text, kept separate from the photo caption for copying to X."""
    hits = [s for s in spec['segments'] if s['selected']]
    if spec['key'] == 'weekly':
        heading = "Weekly High / Low Forecast"
        subject = "week"
        windows = [f"• Q{s['q']} — {s['name'].title()}" for s in hits]
    else:
        heading = (spec['day'].strftime('%A') + "’s High / Low Forecast"
                   if spec['key'] == 'daily' else spec['title'].split(' HIGH')[0] + " High / Low Forecast")
        subject = "day" if spec['key'] == 'daily' else spec['title'].split(' HIGH')[0]
        windows = [f"• {('Q' + str(s['q']) + ' — ') if spec['key']=='daily' else ''}{s['name']} | {s['start']:%H:%M}–{s['end']:%H:%M}" for s in hits]
    if spec['closed']:
        body = "Market closed. No forecast."
    elif not hits:
        body = "No SXn high / low window identified."
    else:
        body = "Watch these windows:\n" + '\n'.join(windows)
    hook = "⏰ The next high or low is coming. Be ready.\n\n" if hits and not spec['closed'] else ""
    return f"{hook}{heading}\n\n{body}\n\nNew York time.\nFLS.Trade"


def send_x_text(path, text, photo_message_id):
    import requests
    token = os.environ.get('TELEGRAM_BOT_TOKEN')
    if not token:
        raise SystemExit('Missing TELEGRAM_BOT_TOKEN.')
    try:
        response = requests.post(
            f'https://api.telegram.org/bot{token}/sendMessage',
            json={'chat_id': PRIVATE_CHAT_ID, 'text': text,
                  'reply_parameters': {'message_id': photo_message_id}},
            timeout=(15, 60))
        response.raise_for_status()
        result = response.json()
        message = result.get('result', {})
        if (not result.get('ok') or message.get('chat', {}).get('id') != PRIVATE_CHAT_ID
                or not message.get('message_id') or message.get('text') != text):
            raise SystemExit('X caption delivery was not confirmed.')
        return {'chat_id': PRIVATE_CHAT_ID, 'message_id': message['message_id']}
    except (requests.RequestException, ValueError):
        raise SystemExit('X caption request failed; delivery is unconfirmed.') from None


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
    p.add_argument('--test-week',action='store_true')
    p.add_argument('--full-week',action='store_true')
    args=p.parse_args()
    day=(date.fromisoformat(args.date) if args.date else
         scheduled_date(datetime.now(timezone.utc)) if args.scheduled else datetime.now(TEHRAN).date())
    failures=[]
    specs=report_specs(day)
    if args.test_week:
        if day.weekday()!=0:
            raise SystemExit('Test week date must be a Monday.')
        specs=[report_specs(day-timedelta(days=1))[-1]]+specs
    dated_specs=[(day,spec) for spec in specs]
    if args.full_week:
        if day.weekday()!=0:
            raise SystemExit('Full week date must be a Monday.')
        sunday=day-timedelta(days=1)
        dated_specs=[(sunday,report_specs(sunday)[-1])]
        for offset in range(5):
            report_day=day+timedelta(days=offset)
            dated_specs.extend((report_day,spec) for spec in report_specs(report_day))
    for report_day,spec in dated_specs:
        path=Path(args.output_dir)/f"FLS_private_{spec['key']}_{report_day.isoformat()}.png"
        render(spec,path)
        print('Generated:',path)
        if args.send:
            caption=clock_caption(spec)
            try:
                photo = deliver(path,caption,send_private,expected_chat_id=PRIVATE_CHAT_ID)
                deliver(path, x_caption(spec),
                        lambda p, text: send_x_text(p, text, photo['message_id']),
                        expected_chat_id=PRIVATE_CHAT_ID, report_suffix='_x_caption')
            except SystemExit as error:
                failures.append(f"{spec['key']}: {error}")
    if failures:
        raise SystemExit('\n'.join(failures))


if __name__=='__main__':
    main()
