from pathlib import Path
from io import BytesIO
import math, copy, json
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader, PdfWriter, Transformation

ROOT = Path.cwd()
TMP = ROOT / 'tmp/pdfs'
OUT = ROOT / 'output/pdf'
OUT.mkdir(parents=True, exist_ok=True)
SRC = ROOT / '35X45_WEST VILLA_UPDATED PLANS_11.02.2026.pdf'
reader = PdfReader(SRC)
geo = json.loads((TMP/'audit_geometry.json').read_text(encoding='utf-8-sig'))
ANGLE = 119.37225
NAVY = colors.HexColor('#19354A')
TEAL = colors.HexColor('#176D79')
INK = colors.HexColor('#253642')
GRAY = colors.HexColor('#657780')
PALE = colors.HexColor('#EDF3F5')
AMBER = colors.HexColor('#985616')
for name, fn in [('Regular','arial.ttf'),('Bold','arialbd.ttf'),('Italic','ariali.ttf')]:
    pdfmetrics.registerFont(TTFont(name, 'C:/Windows/Fonts/'+fn))
styles = {
    'body': ParagraphStyle('body',fontName='Regular',fontSize=9.5,leading=13.3,textColor=INK,spaceAfter=6),
    'small': ParagraphStyle('small',fontName='Regular',fontSize=8.2,leading=11.0,textColor=INK),
    'table': ParagraphStyle('table',fontName='Regular',fontSize=8.4,leading=11.4,textColor=INK),
    'head': ParagraphStyle('head',fontName='Bold',fontSize=8.4,leading=11.4,textColor=colors.white),
}

def para(c, text, x, y, width, kind='body'):
    p = Paragraph(text, styles[kind]); _, h = p.wrap(width, 2000)
    p.drawOn(c,x,y-h)
    return y-h-7

def tab(c, heads, rows, widths, x, y, kind='table'):
    data = [[Paragraph(str(t),styles['head']) for t in heads]]
    for row in rows: data.append([Paragraph(str(t),styles[kind]) for t in row])
    t=Table(data,colWidths=widths,hAlign='LEFT')
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),NAVY),('VALIGN',(0,0),(-1,-1),'TOP'),
        ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
        ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),
        ('LINEBELOW',(0,0),(-1,0),0.5,NAVY),
    ]))
    _,h=t.wrap(sum(widths),2000)
    if y-h<48: raise RuntimeError(f'Table overflow: bottom={y-h:.1f}')
    t.drawOn(c,x,y-h); return y-h-12

def heading(c, title, subtitle, page, size=(595.276,841.89)):
    w,h=size
    c.setFillColor(TEAL);c.rect(35,h-38,28,3,fill=1,stroke=0)
    c.setFillColor(NAVY);c.setFont('Bold',20);c.drawString(35,h-67,title)
    c.setFillColor(GRAY);c.setFont('Regular',9);c.drawString(35,h-86,subtitle)
    c.setStrokeColor(colors.HexColor('#CBD8DD'));c.line(35,42,w-35,42)
    c.setFillColor(GRAY);c.setFont('Regular',7.5)
    c.drawString(35,28,'MERUSREE VILLA  |  Andhra / Telugu Vastu review  |  23 October 2026')
    c.drawRightString(w-35,28,str(page))
    return h-111

def sub(c,text,x,y):
    c.setFillColor(TEAL);c.setFont('Bold',11);c.drawString(x,y,text);return y-12

def compass(c,cx,cy,r=35,angle=0):
    # angle is source-to-world clockwise rotation; draw world axes in source coordinates.
    c.setLineWidth(.7)
    for label,dx,dy in [('N',0,1),('E',1,0),('S',0,-1),('W',-1,0)]:
        a=math.radians(angle)
        xx=math.cos(a)*dx-math.sin(a)*dy; yy=math.sin(a)*dx+math.cos(a)*dy
        # inverse of the plan's clockwise rotation in a y-up coordinate system.
        color=TEAL if label=='N' else GRAY
        c.setStrokeColor(color);c.setFillColor(color)
        c.line(cx,cy,cx+xx*r,cy+yy*r)
        if label=='N':
            nx,ny=cx+xx*r,cy+yy*r
            p=c.beginPath();p.moveTo(nx,ny);p.lineTo(nx-xx*8-yy*3,ny-yy*8+xx*3);p.lineTo(nx-xx*8+yy*3,ny-yy*8-xx*3);p.close();c.drawPath(p,fill=1,stroke=0)
        c.setFont('Bold' if label=='N' else 'Regular',10)
        c.drawCentredString(cx+xx*(r+13),cy+yy*(r+13)-3,label)

def merge_plan(target, idx, crop, box, clockwise=ANGLE, mark=False):
    src=copy.deepcopy(reader.pages[idx]); src.cropbox.lower_left=(crop[0],crop[1]);src.cropbox.upper_right=(crop[2],crop[3])
    src.mediabox.lower_left=(crop[0],crop[1]);src.mediabox.upper_right=(crop[2],crop[3])
    a=math.radians(-clockwise);co,si=math.cos(a),math.sin(a)
    pts=[(co*x-si*y,si*x+co*y) for x in [crop[0],crop[2]] for y in [crop[1],crop[3]]]
    minx,maxx=min(x for x,y in pts),max(x for x,y in pts)
    miny,maxy=min(y for x,y in pts),max(y for x,y in pts)
    x,y,w,h=box;s=min(w/(maxx-minx),h/(maxy-miny))
    tx=x+(w-(maxx-minx)*s)/2-minx*s;ty=y+(h-(maxy-miny)*s)/2-miny*s
    tr=Transformation((co*s,si*s,-si*s,co*s,tx,ty))
    target.merge_transformed_page(src,tr,over=True)
    if mark:
        buf=BytesIO(); cc=canvas.Canvas(buf,pagesize=(float(target.mediabox.width),float(target.mediabox.height)))
        def point(px,py):
            px=px/1273*841.89;py=(1800-py)/1800*1190.55
            return co*s*px-si*s*py+tx,si*s*px+co*s*py+ty
        pc=geo['pages'][idx]['plot_center_px'];cx,cy=point(*pc)
        cc.setStrokeColor(TEAL);cc.setLineWidth(.7);cc.line(cx-6,cy,cx+6,cy);cc.line(cx,cy-6,cx,cy+6)
        cc.setFillColor(TEAL);cc.setFont('Bold',7);cc.drawString(cx+8,cy+4,'C')
        cc.save();buf.seek(0);target.merge_page(PdfReader(buf).pages[0])

crop=(70,123,783,1144)

# Three sheets: north-up main plan plus complete, upright source for dimension reading.
sz=(1683.78,1190.55)
direction_base=TMP/'direction_base.pdf'
c=canvas.Canvas(str(direction_base),pagesize=sz)
floors=['Ground floor','First floor','Second floor - Option 1']
keyrows=[
 [('House door','NE-facing ~29 deg'),('Living','East'),('Pooja unit','Southeast'),('Hob','South'),('Guest bedroom','West'),('Staircase','North'),('Parking','Northwest')],
 [('Suite 01','East'),('Bedroom 02','West'),('Suite WC','SE / S'),('Bedroom 02 WC','S / SE'),('Lounge','Northwest'),('Study alcove','Northeast'),('Staircase','North')],
 [('Suite 2','East'),('Suite WC','SE / S'),('Office','SE / S'),('Study alcove','Northeast'),('Indoor lounge','Southwest / centre'),('Outdoor lounge','W / NW'),('Staircase','North')]
]
for i,f in enumerate(floors):
    c.setTitle('Villa plans with directions from Plan.xlsx')
    c.setFillColor(NAVY);c.setFont('Bold',27);c.drawString(42,1144,f)
    c.setFillColor(GRAY);c.setFont('Regular',12);c.drawString(42,1120,'North-up plan matched to Excel orientation. Original drawing geometry and dimensions retained.')
    c.setStrokeColor(colors.HexColor('#CEDCE2'));c.line(1210,120,1210,1092)
    c.setFillColor(TEAL);c.setFont('Bold',17);c.drawCentredString(610,1076,'NORTH')
    c.drawCentredString(610,92,'SOUTH')
    c.saveState();c.translate(34,596);c.rotate(90);c.drawCentredString(0,0,'WEST');c.restoreState()
    c.saveState();c.translate(1180,596);c.rotate(90);c.drawCentredString(0,0,'EAST');c.restoreState()
    compass(c,1100,1045,28)
    c.setFillColor(NAVY);c.setFont('Bold',16);c.drawString(1240,1078,'Original sheet - reading copy')
    c.setFillColor(GRAY);c.setFont('Regular',10);c.drawString(1240,1058,'Upright text; use the compass below for directions.')
    c.setStrokeColor(colors.HexColor('#CEDCE2'));c.rect(1240,472,390,560,fill=0,stroke=1)
    compass(c,1320,395,35,ANGLE)
    para(c,'<b>Compass for upright source</b><br/>Top edge: SE, bearing 119 deg<br/>Right edge: SW, bearing 209 deg<br/>Bottom edge: NW, bearing 299 deg<br/>Left edge: NE, bearing 29 deg',1390,450,230,'body')
    tab(c,['Feature','Approximate sector'],keyrows[i],[165,225],1240,315)
    para(c,'<b>Orientation basis:</b> Excel picture rotation 119.37225 deg clockwise, verified in native Excel. This is worksheet alignment, not a surveyed site bearing. The source title says "west villa"; this copy follows the supplied Excel. Sector labels use the plot centre. [C = plot centre]',48,70,1575,'body')
    c.setFillColor(GRAY);c.setFont('Regular',8);c.drawRightString(1635,20,f'Source page {i+1} of 6 | Drawing date 11.02.2026 | NTS | Review sheet {i+1}/3')
    c.showPage()
c.save()
base=PdfReader(direction_base);w=PdfWriter()
for i,p in enumerate(base.pages):
    merge_plan(p,i,crop,(68,125,1108,920),mark=True)
    merge_plan(p,i,(0,0,841.89,1190.55),(1249,481,372,542),clockwise=0)
    w.add_page(p)
w.add_metadata({'/Title':'Villa - first three plans with Excel-aligned directions','/Author':'Codex','/Subject':'North-up orientation from Plan.xlsx; not a surveyed bearing'})
with (OUT/'Villa_Plans_With_Directions.pdf').open('wb') as fp:w.write(fp)

# Detailed report; figures are merged as original vector artwork after text layout.
report_base=TMP/'report_base.pdf'
c=canvas.Canvas(str(report_base),pagesize=(595.276,841.89))
c.setTitle('Andhra Telugu Vastu review - three villa floors')
map_pages=[]

y=heading(c,'Vastu review of three floors','Plan-based assessment using the supplied Excel directions',1)
y=para(c,'<b>Overall observed compliance: 53/100.</b> The plan has favorable features, but substantial departures from the selected Andhra / Telugu preferences remain. The principal concerns are the southeast shrine, south-positioned hob, north stair core, northwest-pointing suite bedheads, and a first-floor WC above the ground-floor kitchen.',35,y,525)
y=tab(c,['Floor','Earned / assessed','Score','Coverage'],[
 ['Ground floor','47 / 87','54 / 100','87 / 100'],
 ['First floor','31 / 59','53 / 100','59 / 65'],
 ['Second floor - Option 1','30 / 59','51 / 100','59 / 65'],
 ['Whole villa','108 / 205','53 / 100','205 / 230 (89%)'],
],[185,125,100,115],35,y)
y=sub(c,'Read the orientation before the score',35,y)
y=para(c,'The original PDF is titled a west villa. The Excel picture is rotated <b>119.37225 deg clockwise</b>, confirmed using native Microsoft Excel. That makes the house door northeast-facing, approximately 29 deg, and the parking frontage northwest-facing, approximately 299 deg. All conclusions in this report follow the Excel orientation requested by you. A site survey must resolve the title mismatch before design changes.',35,y,525)
y=sub(c,'What works well',35,y)
y=para(c,'The main house door is in the northeast zone. Living is broadly east, guest accommodation is west, and the attached ground-floor toilet is northwest. The upper lounge and terrace offer northwest social space. The stair turns clockwise, and a lightwell supports light and ventilation.',35,y,525)
y=sub(c,'What to resolve first',35,y)
y=para(c,'1. Confirm the actual site bearing and room allocation.<br/>2. Relocate the shrine toward true NE, N or E.<br/>3. Review kitchen location, cooking direction and the WC above it.<br/>4. Reorient the suite beds and desks where the rooms allow.<br/>5. Review the north stair and E/NE lift core with the architect before altering structure.',35,y,525)
y=para(c,'The score is a transparent, report-specific comparison with traditional preferences. It is not a classical certification, a scientific measure, or a prediction of health, wealth or relationships. Andhra practice varies; this report identifies the significant differences. Sources [R1]-[R8] are listed on page 11.',35,y,525,'small')
c.showPage()

y=heading(c,'Orientation and assessment basis','Why the Excel picture rotation matters',2)
y=para(c,'<b>Inputs:</b> PDF pages 1-3 only: Ground Floor, First Floor, and Second Floor Plan - Option 1. The source PDF has six pages; later options and roof drawings are outside this review. The drawing date printed on the sheets is 11.02.2026. The workbook contains one image on Sheet1 and NORTH / WEST / EAST / SOUTH labels in O9 / G26 / V26 / O45.',35,y,525)
c.drawImage(str(TMP/'native_excel-1.png'),65,y-285,width=465,height=285,preserveAspectRatio=True,anchor='c',mask='auto')
y-=297
y=para(c,'Native Excel rendering of the supplied workbook. A generic spreadsheet preview omitted the picture rotation; native Excel and the stored DrawingML angle agree. The angle describes the picture alignment relative to worksheet north. It does not prove true or magnetic site north.',35,y,525,'small')
y=tab(c,['Original PDF direction','Bearing after Excel alignment'],[['Page top','119.37 deg (SE)'],['Page right','209.37 deg (SW)'],['Page bottom','299.37 deg (NW)'],['Page left','29.37 deg (NE)']],[260,265],35,y)
y=para(c,'<b>Method:</b> approximate room rectangle midpoints are compared with the centre of the red plot boundary, using eight 45-deg compass sectors. Bearings run clockwise from worksheet north. Each floor is aligned by its own plot boundary. Room footprints can span sectors; a midpoint is an aid, not a surveyed room boundary. Near-boundary rooms are labelled with both sectors. Approximate whole-degree bearings are sufficient for this review.',35,y,525)
y=para(c,'<b>Regional convention:</b> the principal reference is Andhra author Chilakamarthi, supported by a North Andhra practitioner guide and SubhaVaastu. NE is Eesanya, SE is Agneya, SW is Nairuthi and NW is Vayavya. The chosen baseline prefers NE puja, SE kitchen, SW owner bedroom and lighter N/E areas. [R1, R2]',35,y,525,'small')
c.showPage()

inventories=[
 [('Living','E ~97 deg','Favorable broad zone for living.'),('Pooja unit','SE ~129 deg','Departing from NE / E / N preference.'),('Kitchen / hob','Kitchen spans SE-S; hob S ~173 deg','Cook faces SW ~209 deg.'),('Dining','SW ~212 deg','Usable; keep centre circulation clear.'),('Guest bedroom','W ~261 deg','Bedhead SW ~209 deg.'),('Guest toilet','NW ~293 deg','Generally favorable WC location.'),('Stair / powder / lift','Stair N; powder N/NNE; lift E/NE','Core needs detailed review.'),('Door / parking','Door NE ~29 deg; parking NW','House door and parking entry are different.')],
 [('Suite 01','E ~97 deg','Likely secondary rather than ideal SW owner zone.'),('Suite bedhead','NW ~299 deg','Reorient toward S or E if practical.'),('Suite WC / closet','WC SE/S ~154 deg; closet SE','WC over utility and part of kitchen below.'),('Bedroom 02','W ~253 deg','Best available upper bedroom for owner use.'),('Bedroom 02 WC','S/SE ~159 deg','WC pan above ground-floor kitchen.'),('Study alcove','NE ~50 deg','Desk faces SW ~209 deg as drawn.'),('Party lounge / balcony','Lounge NW ~323 deg; balcony W','Reasonable secondary/social uses.'),('Stair / lift','Stair N; lift E with NE overlap','Shared vertical core is unchanged.')],
 [('Suite 2','E ~96 deg','No bedroom in the true SW sector.'),('Suite bedhead','NW ~299 deg','Same bed orientation issue as Suite 01.'),('Suite WC / closet','WC SE/S ~155 deg; closet SE','WC approximately stacks above first-floor WC.'),('Study alcove','NE ~50 deg','Desk faces SW ~209 deg.'),('Study / home office','SE/S ~158 deg','Large desk faces SE ~119 deg.'),('Indoor lounge','SW ~210 deg and central spillover','Southwest remains a social space.'),('Outdoor lounge','W/NW ~294 deg','Keep it open; confirm terrace drainage.'),('Stair / lightwell','N core; skylight S of centre','Maintain light and access.')]
]

def map_page(idx,page):
    y=heading(c,floors[idx]+' - room map','North-up figure. C marks the plot centre. Approximate bearings from worksheet north.',page)
    compass(c,520,701,23)
    c.setFillColor(TEAL);c.setFont('Bold',10);c.drawCentredString(277,721,'NORTH')
    c.setFont('Regular',8);c.setFillColor(GRAY);c.drawCentredString(277,330,'SOUTH')
    c.drawString(35,520,'W');c.drawString(550,520,'E')
    map_pages.append((page-1,idx,(49,341,485,365)))
    y=tab(c,['Feature','Position','Meaning'],inventories[idx],[119,178,228],35,310,'small')
    c.showPage()

map_page(0,3)

ground_rows=[
 ['Entry / approach','NE door location and outward NE-facing axis are broadly acceptable. The NW parking approach is a separate opening. Exact threshold and pada require survey. [R1, R2]','5 / 6'],
 ['Kitchen and cooking','Room crosses SE/S, but the hob is near due S. Cook faces SW, rather than preferred E. Two wet counters are drawn; sink and hob separation needs a dimensioned fit-out. Location 5/9, facing 0/4, water separation 1/2. [R1, R7]','6 / 15'],
 ['Pooja unit','The unit is wholly in SE by plot-centre rays (~125-137 deg). NE is preferred, E/N accepted alternatives. Seek a shrine in the NE portion of living / foyer, outside the lift and stair footprint. Worshipper facing is not specified. [R1, R5]','2 / 7'],
 ['Bedroom zoning','West guest room is acceptable as secondary accommodation. It is not a true SW owner bedroom. Keep owner allocation separate from guest-room suitability. [R1, R4]','8 / 10'],
 ['Furniture orientation','Guest pillows are at the original right wall, meaning head toward SW ~209 deg. Partial credit because it is oblique to S; a true S/E head direction is preferred. [R1, R4]','6 / 10'],
 ['Toilets','Guest WC is NW (6/6). Powder room is N/NNE near the stair/core (0/4), rather than a preferred W/NW service position. It is not justified to label it a full NE-corner WC. [R1, R2, R6]','6 / 10'],
 ['Stair and lift','Stair is mainly N with some NE extent (1/6). Turns are clockwise (2/2). Lift is E with NE overlap near the core (0/2). This penalty concerns that overlap, not a blanket ban on all E lifts. [R1, R3]','3 / 10'],
 ['Centre / Brahmasthan','Dining and circulation leave part of the middle usable. It is not an open central court. Keep this area free of new partitions or heavy fixed storage. Core position is scored separately above. [R2]','7 / 10'],
 ['Light and ventilation','Openings, yard and lightwell are shown. Keep them clear. Actual air movement, shadowing and setback dimensions are unavailable.','4 / 5'],
 ['Visible stacking','First-floor Bedroom 02 WC, including its pan, overlaps the main kitchen below. This is a traditional hygiene/separation concern. Hidden service routes remain unassessed. [R2]','0 / 4'],
]
y=heading(c,'Ground floor - detailed review','Observed score 47 / 87 = 54 / 100. Thirteen applicable points are unassessed.',4)
y=tab(c,['Criterion','Assessment and action','Points'],ground_rows,[103,365,57],35,y)
para(c,'Immediate priorities: confirm bearing, move the SE shrine, review the hob and the WC above the kitchen. A conventional NE shrine may share the broad entrance zone; its exact siting needs a furniture plan, not a room-name swap.',35,y,525,'small')
c.showPage()

map_page(1,5)
first_rows=[
 ['Bedroom zoning','Suite 01 is E, while Bedroom 02 is W. No bedroom occupies true SW. If choosing among the existing rooms, W Bedroom 02 is the stronger owner-room alternative. The word "suite" does not establish master-bedroom compliance. [R1, R4]','6 / 10'],
 ['Bed and desk facing','Suite 01 pillows point NW ~299 deg (0/5). Bedroom 02 pillows point SW ~209 deg (3/5). The small study is in NE, but its chair faces SW; a favorable desk location does not correct the facing. Reposition furniture toward S/E head and N/E study facing. [R1, R4]','3 / 10'],
 ['Toilet placement','Both toilets are near the S/SE boundary (~154-159 deg), not NE or SW. Give partial credit under the selected regional service-zone convention. Sources differ about exact SE/S bathroom subdivisions. Confirm WC axis, exhaust and drainage. [R2, R6]','7 / 10'],
 ['Stair and lift','Same N stair and E/NE lift footprint as below. Clockwise turns are favorable; north/NE structural occupation is the main departure. NW stairs are accepted in some Telugu schools, but this stair is predominantly N. [R1, R3]','3 / 10'],
 ['Centre / Brahmasthan','Corridor leaves an accessible middle. Maintain its clear width and avoid enclosing it as a store. This assesses circulation only; it does not repeat the stair penalty. [R2]','8 / 10'],
 ['Light and ventilation','Bay windows, balcony and lightwell are favorable visible provisions. Verify usable openings and guards with the architect.','4 / 5'],
 ['Sensitive stacking','Bedroom 02 toilet sits above the main kitchen. The suite WC spans the ground utility and part of the kitchen strip; its pan is over utility. These are different overlaps and should not be confused. Re-plan wet areas if feasible. [R2]','0 / 4'],
]
y=heading(c,'First floor - detailed review','Observed score 31 / 59 = 53 / 100. Six of 65 applicable points are unassessed.',6)
y=tab(c,['Criterion','Assessment and action','Points'],first_rows,[103,365,57],35,y)
y=sub(c,'Use the favorable zones deliberately',35,y)
y=para(c,'The NW party lounge is a reasonable secondary use. The W bedroom is more useful for owner allocation than treating the E suite as automatically ideal. Keep the NE study light; turn the work position toward N/E where the desk and circulation allow. There is no requirement to add another kitchen or shrine on this floor.',35,y,525)
y=para(c,'Furniture changes are the simplest intervention. Moving a WC, stair, lift or structural wall requires a coordinated architectural, structural and services revision; the plan alone cannot establish feasibility.',35,y,525,'small')
c.showPage()

map_page(2,7)
second_rows=[
 ['Bedroom zoning','The only bedroom, Suite 2, is E. It can serve as a secondary room, but it does not provide the traditional SW owner-bedroom preference. SW is mainly lounge area. A conversion requires full access, window and structure checks. [R1, R4]','4 / 10'],
 ['Bed and desk facing','Suite pillows point NW ~299 deg (0/6). The NE alcove desk faces SW ~209 deg (0/2). The larger office desk faces SE ~119 deg, giving limited credit for being oblique to E (1/2). Turn the bedhead toward S/E and desks toward N/E if room geometry permits. [R1, R4]','1 / 10'],
 ['Toilet placement','Suite WC is SE/S (~155 deg). Partial credit because it avoids NE and centre but sits near a school-dependent sector boundary. It is not a SW toilet. Toilet axis and service details are not measured. [R2, R6]','7 / 10'],
 ['Stair and lift','Same N stair and E/NE lift core. Retain safe stair dimensions. Odd/even step counts are disputed; altering risers solely to meet a count is not recommended. Clockwise turns remain favorable. [R1, R3]','3 / 10'],
 ['Centre / Brahmasthan','The indoor lounge and passage leave usable circulation. Keep the middle free of heavy new storage and permanent enclosures. The centre is not an open court. [R2]','8 / 10'],
 ['Light / terrace','Skylight, openings and W/NW terrace provide light and open space. A W/NW terrace is not itself a defect, but it does not prove the traditional N/E-open, S/W-heavy site balance.','4 / 5'],
 ['Visible stacking','Suite WC broadly stacks above the first-floor suite WC, which is preferable to creating a new wet zone over a bedroom or shrine. Minor closet widths differ and need plumbing coordination. This does not remove the lower kitchen overlap. [R2]','3 / 4'],
]
y=heading(c,'Second floor - detailed review','Option 1 only. Observed score 30 / 59 = 51 / 100. Six points are unassessed.',8)
y=tab(c,['Criterion','Assessment and action','Points'],second_rows,[103,365,57],35,y)
y=para(c,'The outdoor area is a terrace / lounge, not an overhead water tank location. The source text mentions a bar counter, but its final fit-out is not clearly resolved in the drawing. If a hob or wet bar is intended, confirm its exact location, water connection and exhaust before extending this assessment.',35,y,525)
y=para(c,'The roof tank, solar equipment, terrace falls and rainwater routes are outside these three sheets. They have not been treated as compliant by assumption.',35,y,525,'small')
c.showPage()

y=heading(c,'Across the floors','Sensitive overlaps and practical change priorities',9)
y=tab(c,['Element','Observed relationship','Priority'],[
 ['Kitchen and WC','First-floor Bedroom 02 WC substantially overlaps ground-floor main kitchen. Its pan also lies above the kitchen footprint.','High'],
 ['Utility and WC','First-floor suite bathroom overlaps utility and upper kitchen strip. Pan aligns over utility. Second-floor WC approximately repeats this wet stack.','High review'],
 ['Pooja stack','Above the shrine is bedroom-edge / closet use on the upper floors. No upper WC or drawn bed directly over the unit is evident. Its SE location remains a separate issue.','Relocate shrine'],
 ['Stair / lift','Core repeats through the three floors. This is one shared building arrangement, not three unrelated structural problems.','Design review'],
 ['Beds and desks','Suite bedheads NW; guest / Bedroom 02 bedheads SW. Small desks face SW, large office desk SE.','Furniture first'],
],[110,335,80],35,y)
y=sub(c,'Sequence of changes',35,y)
y=para(c,'<b>1. Establish orientation.</b> Obtain the site survey, true-north reference and measured doorway location. Resolve the source title versus Excel alignment before freezing changes.<br/><b>2. Revise furniture and shrine.</b> Test S/E bedheads, N/E desk facing and a NE/N/E shrine outside the core. Preserve usable room access.<br/><b>3. Coordinate kitchen and wet areas.</b> Study a true-SE cooking position with an E-facing cook. Review relocating the first-floor WC above the kitchen and route soil pipes away from cooking / shrine spaces.<br/><b>4. Review structural zoning.</b> If the villa is unbuilt, compare revised core and owner-room options. In a built villa, establish feasibility before moving stairs, lift pits or load-bearing elements.<br/><b>5. Reassess the revised drawings.</b> Recompute sectors and scores after the architect provides dimensioned changes.',35,y,525)
y=para(c,'These recommendations concern layout and use. No claim is made that objects, colours, crystals or ritual substitutes correct a physical placement. Structural stability, fire escape, accessibility, ventilation and waterproofing remain design requirements.',35,y,525,'small')
c.showPage()

y=heading(c,'How the scores were calculated','A declared comparison rubric, with unknowns kept visible',10)
y=tab(c,['Criterion','Base weight','Ground','First / second'],[
 ['Entry / approach','10','6 assessed; 4 unknown','Not applicable'],
 ['Kitchen and cooking','15','15 assessed','Not applicable'],
 ['Pooja','10','7 assessed; 3 unknown','Not applicable'],
 ['Bedroom zoning','10','10 assessed','10 assessed'],
 ['Furniture orientation','10','10 assessed','10 assessed'],
 ['Toilet location','10','10 assessed','10 assessed'],
 ['Stair and lift','10','10 assessed','10 assessed'],
 ['Central circulation','10','10 assessed','10 assessed'],
 ['Visible daylight / openings','5','5 assessed','5 assessed'],
 ['Sensitive stacking','10','4 assessed; 6 unknown','4 assessed; 6 unknown'],
 ['Applicable maximum','100','100','65 each'],
],[212,70,120,123],35,y)
y=para(c,'<b>Formula:</b> score = earned points / assessed applicable points x 100, rounded to the nearest whole number. Partial credit reflects secondary locations, oblique furniture directions and practitioner variation. Full credit requires the selected preference to be visible in the plan. The cited sources do not prescribe these weights.',35,y,525)
y=para(c,'<b>Whole villa:</b> (47 + 31 + 30) / (87 + 59 + 59) = 108 / 205 = 52.7%, shown as 53/100. Coverage is 205 / 230 = 89.1%. Upper floors exclude the 35 kitchen / shrine / external-entry points. Shared core and stacking conditions affect each floor score; the aggregate is a weighted floor assessment, not a count of independent defects.',35,y,525)
y=para(c,'<b>Unknowns:</b> exact door subdivision / threshold (4 ground-floor points), worshipper / deity facing (3 ground-floor points), and hidden services / levels within stacking (6 points per floor). The 25 unassessed applicable points are neither passes nor failures. Against all 230 applicable points, the mathematical score interval is 47-58/100 if those unknowns receive zero to full credit. This interval excludes uncertainty from an incorrect site bearing.',35,y,525)
y=para(c,'<b>Outside this plan-only rubric:</b> surveyed bearing, site slope, road levels and street thrust (veedhi shoola), setbacks, borewell / sump / septic locations, overhead tank, rainwater falls, structural columns, actual occupancy, detailed WC axes, exhaust and final furniture. The score must not be read as full-site certification.',35,y,525,'small')
c.showPage()

y=heading(c,'Tradition, variations and references','Primary practitioner sources accessed 23 October 2026',11)
y=para(c,'There is no single universal numerical Andhra Vastu standard. This review uses common Telugu household preferences and reports material variations. NW stairs are accepted by SubhaVaastu; some other texts prefer S/SW/W. Toilet subdivisions also differ, including SW acceptance in the North Andhra guide versus objections elsewhere. The toilets in this villa are near S/SE, so calling them SW would be a geometry error. [R1-R3, R6]',35,y,525)
refs=json.loads((TMP/'vastu_research.json').read_text(encoding='utf-8-sig'))['sources']
refnotes={
 'R1':'Printed pp. 10-13 (puja / kitchen), 14-18 (bedrooms / toilets), 20 (stairs), 23-24 (doors), 43 (site balance). PDF page numbers are 14 greater than printed pages.',
 'R2':'Explicit North Andhra guidance for Srikakulam, Vizag and Vizianagaram. Room placement, wet-area separation, central space and N/E openness.',
 'R3':'Internal / external stairs are distinguished. NW internal stairs accepted; N/NE discouraged. Compulsory step-count rules disputed.',
 'R4':'SW owner bedroom, S/W alternatives, and head S/E. Actual use matters more than the suite label.',
 'R5':'Shrine placement and toilet separation. Upper-floor puja acceptance varies from ground-floor preference in other texts.',
 'R6':'Room-specific toilet placement and differences between bathing-only space and WC.',
 'R7':'SE kitchen, NW alternative, E-facing cook, separated wet / hot functions.',
 'R8':'Facing direction must be checked against actual plot and doorway; a west-facing label alone is insufficient.'
}
for r in refs:
    y=para(c,f'<b>[{r["id"]}] {r["author"]}.</b> <link href="{r["url"]}" color="#176D79">{r["title"]}</link><br/>{refnotes[r["id"]]}',35,y,525,'small')
y=sub(c,'To complete a site-specific review',35,y-2)
y=para(c,'Provide the architect with the north-referenced site survey, doorway dimensions, furniture and fixture plan, soil / waste pipe routes, roof services plan and final owner-bedroom allocation. These resolve the most important uncertainties. Recheck the placement after any rotation, mirroring or alternative floor selection.',35,y,525,'small')
c.save()

rb=PdfReader(report_base);rw=PdfWriter()
for pn,p in enumerate(rb.pages):
    for pageidx,srcidx,box in map_pages:
        if pn==pageidx: merge_plan(p,srcidx,crop,box,mark=True)
    rw.add_page(p)
rw.add_metadata({'/Title':'Andhra Telugu Vastu analysis - three villa floors','/Author':'Codex','/Subject':'Plan-based traditional Vastu assessment with explicit scores and uncertainty'})
with (OUT/'Villa_Andhra_Vastu_Analysis.pdf').open('wb') as fp: rw.write(fp)

for fn,n in [('Villa_Plans_With_Directions.pdf',3),('Villa_Andhra_Vastu_Analysis.pdf',11)]:
    rr=PdfReader(OUT/fn);assert len(rr.pages)==n,(fn,len(rr.pages))
    print(fn,len(rr.pages),(OUT/fn).stat().st_size)
