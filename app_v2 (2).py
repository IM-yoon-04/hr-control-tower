"""HR Control Tower 2.0 | fully synthetic public demonstration."""
import calendar
from datetime import date, timedelta, datetime
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(page_title="HR Control Tower 2.0", layout="wide", initial_sidebar_state="expanded")
BLUE, PINK, PURPLE, GREEN, GOLD, NAVY = "#92A8D1", "#F7CAC9", "#B8AED6", "#C5D8CE", "#E5C99E", "#536D9B"
PALETTE = [BLUE, PINK, PURPLE, GREEN, GOLD]
TYPES = ["정규직", "무기계약직", "기간제", "전문계약직"]
QUOTA = dict(zip(TYPES, [50, 32, 40, 4]))  # fictional numbers only
GRADES = ["1급", "2급", "3급", "4급", "5급"]
MAT = ["출산전후휴가", "임신기 근로시간 단축", "태아검진시간", "배우자 출산휴가"]
SHORT = ["육아기 근로시간 단축", "임신기 근로시간 단축"]
PERIOD = ["육아휴직", "육아기 근로시간 단축", *MAT]
KINDS = ["승진", "육아휴직", "육아기 근로시간 단축", *MAT, "임금피크제", "복직", "퇴직", "계약종료"]
REF = date(2026, 11, 30)

def fmt(x):
    return f"{Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"

def synthetic_source(updated=False):
    rows=[]
    counts=[46,30,38,3]
    for j,(kind,n) in enumerate(zip(TYPES,counts)):
        for i in range(n):
            k=len(rows)+1
            rows.append(dict(id=f"D{k:03d}", kind=kind, grade=GRADES[min(i//10,4)] if j==0 else "별도 직급체계", hire=date(2018+k%8,1+k%12,1), exit=None, age={4:58,5:57}.get(k,24+k%35), hours=40, business=(["사업 A","사업 B","사업 C"][i%3] if j==2 else "—")))
    if updated:
        rows[2]["exit"]=date(2026,11,25)
        rows.append(dict(id="D118",kind="정규직",grade="5급",hire=date(2026,11,18),exit=None,age=28,hours=40,business="—"))
        rows.append(dict(id="D119",kind="기간제",grade="별도 직급체계",hire=date(2026,11,20),exit=None,age=31,hours=40,business="사업 A"))
    return rows

def ev(id,kind,start,end=None,grade="",hours=None,state="확정"):
    return dict(id=id,kind=kind,start=start,end=end,grade=grade,hours=hours,state=state)

def synthetic_events(updated=False):
    rows=[ev("D001","승진",date(2026,3,1),grade="1급"),ev("D022","승진",date(2026,7,1),grade="2급"),
          ev("D011","육아휴직",date(2026,2,1),date(2026,12,31)),ev("D012","육아휴직",date(2026,8,1),date(2027,3,31)),
          ev("D030","육아휴직",date(2026,10,1),date(2027,3,31)),ev("D020","육아기 근로시간 단축",date(2026,4,1),date(2027,1,31),hours=30),
          ev("D021","육아기 근로시간 단축",date(2026,9,1),date(2027,2,28),hours=35),ev("D047","출산전후휴가",date(2026,11,1),date(2027,1,31)),
          ev("D048","임신기 근로시간 단축",date(2026,11,15),date(2026,12,15),hours=30),ev("D004","임금피크제",date(2026,1,1)),
          ev("D005","임금피크제",date(2027,1,1),state="예정"),ev("D031","육아휴직",date(2026,12,5),date(2027,5,31),state="예정"),
          ev("D092","계약종료",date(2026,12,31),state="예정")]
    if updated: rows += [ev("D035","육아휴직",date(2026,11,20),date(2027,5,31))]
    return rows

def validate(rows):
    ids=[r["id"] for r in rows]
    if not ids or len(ids)!=len(set(ids)): raise ValueError("사원코드 누락 또는 중복")
    for r in rows:
        if not r["id"] or r["kind"] not in TYPES or r["hours"]<=0 or (r["exit"] and r["exit"]<r["hire"]): raise ValueError("명부 필수값 오류")

def active(e,ref,history,forecast=False):
    if e["state"]!="확정" and not forecast: return False
    if e["start"]>ref or (e["end"] and e["end"]<ref): return False
    if e["kind"] in ["육아휴직","출산전후휴가"]:
        if any(r["id"]==e["id"] and r["kind"]=="복직" and e["start"]<r["start"]<=ref and (r["state"]=="확정" or forecast) for r in history): return False
    return True

def snapshot(rows,history,ref,forecast=False):
    out=[]
    for item in rows:
        if item["hire"]>ref or (item["exit"] and item["exit"]<=ref): continue
        r=item.copy()
        his=sorted([x for x in history if x["id"]==r["id"] and x["start"]<=ref and (x["state"]=="확정" or forecast)],key=lambda x:x["start"])
        if any(e["kind"]=="퇴직" or (e["kind"]=="계약종료" and e["start"]<ref) for e in his): continue
        for e in his:
            if e["kind"]=="승진" and e["grade"]: r["grade"]=e["grade"]
        ongoing=[e for e in his if active(e,ref,history,forecast)]
        names={e["kind"] for e in ongoing}
        r["status"]="육아휴직" if "육아휴직" in names else "출산전후휴가" if "출산전후휴가" in names else "단축근로" if names.intersection(SHORT) else "정상근무"
        r["fte"]=0.0 if r["status"]=="육아휴직" else min([1.0]+[e["hours"]/r["hours"] for e in ongoing if e["kind"] in SHORT and e["hours"] is not None])
        r["tenure"]=max(0,(ref-r["hire"]).days/365.2425)
        out.append(r)
    return pd.DataFrame(out,columns=["id","kind","grade","hire","exit","age","hours","business","status","fte","tenure"])

def monthly_data(rows,history):
    result=[]
    for m in range(1,13):
        ref=date(2026,m,calendar.monthrange(2026,m)[1]); d=snapshot(rows,history,ref,m==12); d=d[d.kind=="정규직"]
        q=48 if m<7 else QUOTA["정규직"]
        n=float(d.fte.sum()); result.append(dict(月=m,정원=q,환산현원=n,단순차=q-n,구분="예정" if m==12 else "가상 집계"))
    return pd.DataFrame(result)

def schedules(history):
    out=[]
    for e in history:
        out.append(dict(일자=e["start"],직원코드=e["id"],구분=e["kind"],상태=e["state"]))
        if e["end"] and e["kind"] in PERIOD:
            end=e["end"]+timedelta(days=1) if e["kind"] in ["육아휴직","출산전후휴가"] else e["end"]
            if e["kind"] in ["육아휴직","출산전후휴가"] and any(x["id"]==e["id"] and x["kind"]=="복직" and e["start"]<x["start"]<=end and x["state"]=="확정" for x in history): continue
            out.append(dict(일자=end,직원코드=e["id"],구분="복직 예정" if e["kind"] in ["육아휴직","출산전후휴가"] else e["kind"]+" 종료",상태="예정"))
    return pd.DataFrame(out).sort_values("일자")

st.markdown('''<style>
.stApp{background:#F5F6FA;color:#344054} [data-testid="stSidebar"]{background:#E9EEF7;min-width:255px}
[data-testid="stSidebar"] button{justify-content:flex-start;border:0;border-radius:12px;min-height:43px;text-align:left}
[data-testid="stSidebar"] button[kind="secondary"]{background:transparent;color:#344054}
[data-testid="stSidebar"] button[kind="primary"]{background:#D4DEEF;color:#344054;font-weight:700}
[data-testid="stMetric"]{background:white;border:1px solid #E0E3EA;padding:14px;border-radius:12px}
.block-container{padding-top:2rem;max-width:1650px} h1,h2,h3{color:#344054}
.hr-calendar{width:100%;table-layout:fixed;border-collapse:collapse;background:white;color:#344054}
.hr-calendar td{height:92px;vertical-align:top;border:1px solid #DCE2EC;padding:6px;overflow-wrap:anywhere}
.hr-calendar th{background:#E9EEF7;padding:8px;text-align:center}.event{padding:4px;margin-top:4px;border-radius:5px;font-size:12px}
</style>''',unsafe_allow_html=True)
if "source" not in st.session_state:
    st.session_state.source=synthetic_source(); st.session_state.updated=False; st.session_state.manual=[]; st.session_state.refresh_time=None; st.session_state.page="종합현황"; st.session_state.change_log=None

def nav(name,icon):
    if st.sidebar.button(name,icon=icon,key="nav_"+name,type="primary" if st.session_state.page==name else "secondary",use_container_width=True):
        st.session_state.page=name; st.rerun()
with st.sidebar:
    st.title("HR Control Tower");st.caption("Workforce Management");st.divider();st.caption("WORKFORCE")
    for n,i in [("종합현황","dashboard"),("인사관리","badge"),("인사일정","calendar_month"),("사업별 인력","account_tree"),("임금피크제 관리","person")]:nav(n,f":material/{i}:")
    st.divider();st.caption("MANAGEMENT")
    for n,i in [("급여관리","account_balance_wallet"),("경영평가 계량지표 관리","monitoring"),("AI 분석","auto_awesome")]:nav(n,f":material/{i}:")
    st.divider();st.caption("SETTINGS")
    nav("데이터 관리",":material/database:");nav("설정",":material/settings:");st.caption("VERSION 2.0 · PUBLIC DEMO")

st.markdown('<div style="height:4px;background:linear-gradient(90deg,#F7CAC9 50%,#92A8D1 50%);border-radius:5px;margin-bottom:12px"></div>',unsafe_allow_html=True)
st.info("공개 시연 전용 · 모든 인원·정원·일정은 완전히 새로 만든 가상 데이터입니다. 실제 ERP 및 기관 자료에 연결되지 않습니다.",icon="ℹ️")

def refresh():
    old=st.session_state.source; new=synthetic_source(True); validate(new)
    old_history=synthetic_events(st.session_state.updated)+st.session_state.manual
    new_history=synthetic_events(True)+st.session_state.manual
    old_s=snapshot(old,old_history,REF); new_s=snapshot(new,new_history,REF)
    a=old_s.set_index("id"); b=new_s.set_index("id"); common=a.index.intersection(b.index)
    st.session_state.change_log={"신규":len(b.index.difference(a.index)),"퇴직":len(a.index.difference(b.index)),"상태 변경":int((a.loc[common,"status"]!=b.loc[common,"status"]).sum()),"직급 변경":int((a.loc[common,"grade"]!=b.loc[common,"grade"]).sum())}
    st.session_state.source=new; st.session_state.updated=True
    st.session_state.refresh_time=datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M:%S KST")

def refresh_panel():
    if st.button("ERP 데이터 갱신 (모의)",icon=":material/refresh:",key="refresh_"+st.session_state.page):
        try: refresh(); st.rerun()
        except ValueError as err: st.error(str(err))
    st.caption("최종 갱신: "+(st.session_state.refresh_time or "미실행"))
    if st.session_state.change_log is not None: st.success("가상 명부 검증 및 갱신 · "+" / ".join(f"{k} {v}명" for k,v in st.session_state.change_log.items()))

rows=st.session_state.source; history=synthetic_events(st.session_state.updated)+st.session_state.manual
current=snapshot(rows,history,REF); monthly=monthly_data(rows,history); page=st.session_state.page


def pie(series):
    fig=go.Figure(go.Pie(labels=series.index.astype(str),values=series.values,hole=.62,marker_colors=PALETTE,sort=False,textinfo="label+percent"))
    fig.add_annotation(text=str(int(series.sum())),x=.5,y=.5,showarrow=False,font_size=25);fig.update_layout(height=265,margin=dict(l=10,r=10,t=10,b=10),showlegend=False);st.plotly_chart(fig,use_container_width=True)

def bars(series,color=BLUE):
    fig=go.Figure(go.Bar(y=series.index.astype(str),x=series.values,orientation="h",marker_color=color,text=series.values,textposition="auto"));fig.update_layout(height=240,margin=dict(l=10,r=15,t=5,b=10),yaxis_autorange="reversed",xaxis_title="인원(명)");st.plotly_chart(fig,use_container_width=True)

def evaluation(key):
    st.subheader("경영평가 정·현원 현황")
    m=st.selectbox("기준월",list(range(1,13)),index=10,format_func=lambda m:f"2026년 {m}월",key=key)
    r=monthly.iloc[m-1]; q=r["정원"]; n=r["환산현원"]; gap=r["단순차"]
    for c,(l,v) in zip(st.columns(4),[("정원",f"{q:.0f}명"),("환산현원",fmt(n)+"명"),("정·현원차",fmt(gap)+"명"),("충원율",fmt(n/q*100)+"%")]):c.metric(l,v)
    st.caption("월말 기준 가상 인원 · 단순차 = 정원 − 환산현원 · 공식 3-3 누적차와 다름")
    fig=make_subplots(rows=2,cols=1,shared_xaxes=True,vertical_spacing=.065,row_heights=[.34,.66])
    x=monthly["月"].tolist(); gap=monthly["단순차"].tolist()
    fig.add_trace(go.Scatter(x=x,y=gap,mode="lines+markers+text",name="정·현원차",line=dict(color=NAVY,width=2.7),text=[fmt(v) for v in gap],textposition="top center",hovertemplate="%{x}월 단순차 %{y:.2f}명<extra></extra>"),row=1,col=1)
    for k,color in [("정원",BLUE),("환산현원",PINK)]:
        fig.add_trace(go.Bar(x=x,y=monthly[k],name=k,marker_color=color,customdata=monthly["구분"],hovertemplate="%{x}월 %{y:.2f}명 (%{customdata})<extra></extra>"),row=2,col=1)
    fig.add_hline(y=0,line_color="#A0AEC0",line_dash="dot",row=1,col=1)
    for row in (1,2):fig.add_vrect(x0=11.5,x1=12.5,fillcolor=PINK,opacity=.18,line_width=0,row=row,col=1)
    fig.update_yaxes(title_text="차이(명)",tickformat=".2f",row=1,col=1);fig.update_yaxes(title_text="인원(명)",rangemode="tozero",row=2,col=1)
    fig.update_xaxes(tickmode="array",tickvals=x,ticktext=[f"{v}월" for v in x],range=[.5,12.5],row=2,col=1)
    fig.update_layout(height=440,barmode="group",margin=dict(l=12,r=12,t=20,b=35),legend=dict(orientation="h",y=-.14),hovermode="x unified",paper_bgcolor="white",plot_bgcolor="white")
    st.plotly_chart(fig,use_container_width=True,key="chart_"+key);st.caption("12월 음영 = 예정 시나리오 · 월별 값은 소수 둘째 자리 표시, 내부 계산은 반올림 전 값 사용")


def history_table(h):
    staff=pd.DataFrame(rows).set_index("id")
    result=[]
    for e in h:
        d=snapshot(rows,h,e["start"],forecast=True); match=d[d.id==e["id"]]; grade=match.iloc[0]["grade"] if not match.empty else staff.loc[e["id"],"grade"]
        result.append(dict(월=e["start"].month,적용일=e["start"],직원코드=e["id"],직급=grade,변동구분=e["kind"],변경직급=e["grade"],종료일=e["end"],주당시간=e["hours"],상태=e["state"]))
    return pd.DataFrame(result).sort_values("적용일")

def wage_peak_plan(staff_rows, event_history, ref, retirement_age, years, separate_from, first_rate, later_rate):
    """Fictional cohort model. Registered starts override the age-based assumption."""
    staff=snapshot(staff_rows,event_history,ref)
    staff=staff[staff.kind=="정규직"]
    records=[]
    for _,r in staff.iterrows():
        emp=r['id']
        registered=sorted([e for e in event_history if e['id']==emp and e['kind']=="임금피크제" and (e['end'] is None or e['end']>=ref)],key=lambda e:(e['start'],e['state']!="확정"))
        ongoing=[e for e in registered if active(e,ref,event_history)]
        chosen=ongoing[0] if ongoing else next((e for e in registered if e['start']>ref or e['state']=="예정"),None)
        birth_year=REF.year-int(r['age'])  # synthetic year-age; no personal birth date
        retire_year=birth_year+retirement_age
        if chosen:
            entry=chosen['start']
            status="확정 발령" if chosen['state']=="확정" else "등록 예정"
            # Retirement and separate-quota dates are assumptions, even for registered starts.
            retire_year=entry.year+years-1
        else:
            entry=date(retire_year-years+1,1,1)
            status="모형 예측" if entry>ref else "미등록 후보"
        retire=date(retire_year,12,31)
        separate=date(entry.year+separate_from-1,1,1) if separate_from<=years else None
        if separate and separate<entry:separate=entry
        exits=[e['start'] for e in event_history if e['id']==emp and e['kind'] in ["퇴직","계약종료"] and e['start']>ref]
        if r['exit'] and r['exit']>ref:exits.append(r['exit'])
        early_exit=min(exits) if exits else None
        if early_exit and early_exit<=entry and not ongoing:continue
        if retire<ref and not ongoing:continue
        if early_exit and separate and early_exit<=separate:separate=None
        if early_exit and early_exit<=retire:retire=None
        elapsed=ref.year-entry.year+1 if ongoing else None
        active_year=elapsed if elapsed and elapsed<=years else None
        rate=(first_rate if active_year==1 else later_rate) if active_year else None
        quota="별도정원(가정)" if active_year and active_year>=separate_from else "일반정원(가정)" if active_year else "미확정"
        records.append(dict(직원코드=emp,직급=r['grade'],가상연령=int(r['age']),진입일=entry,진입구분=status,현재적용=bool(ongoing),적용연차=elapsed,별도정원전환일=separate,정년퇴직예상일=retire,기타퇴직예정일=early_exit,정원구분=quota,가상감액률=rate))
    return pd.DataFrame(records,columns=['직원코드','직급','가상연령','진입일','진입구분','현재적용','적용연차','별도정원전환일','정년퇴직예상일','기타퇴직예정일','정원구분','가상감액률'])


def wage_peak_forecast(plan, start_year, count=5):
    def tally(col,y):
        return sum(pd.notna(v) and v.year==y for v in plan[col])
    return pd.DataFrame([dict(연도=y,신규진입=tally('진입일',y),별도정원전환=tally('별도정원전환일',y),정년퇴직=tally('정년퇴직예상일',y)) for y in range(start_year,start_year+count)])


def wage_peak_page():
    st.title("임금피크제 관리")
    st.caption("Wage Peak & Retirement Planning · 정규직 기준 · 가상 인력 전망")
    with st.expander("시뮬레이션 기준 설정 (기관 규정 아님)",expanded=False):
        a,b,c=st.columns(3)
        retirement=a.number_input("정년 연령(가상 연 나이)",min_value=55,max_value=70,value=60,step=1,key="wp_retirement")
        duration=b.number_input("적용 기간(년)",min_value=1,max_value=5,value=3,step=1,key="wp_duration")
        separate=c.number_input("별도정원 전환 연차 (6=전환 없음)",min_value=1,max_value=6,value=2,step=1,key="wp_separate")
        a,b=st.columns(2)
        first=a.number_input("1년차 임금 감액률(%)",min_value=0.0,max_value=100.0,value=10.0,step=1.0,key="wp_rate1")
        later=b.number_input("2년차 이후 임금 감액률(%)",min_value=0.0,max_value=100.0,value=20.0,step=1.0,key="wp_rate2")
        st.caption("미등록자는 연 나이 역산으로 진입연도 추정, 진입일은 1월 1일, 정년퇴직일은 해당 연도 12월 31일로 가정합니다. 등록된 진입일은 우선 적용합니다. 실제 정년일·감액률·별도정원 여부는 확인되지 않았습니다.")
    plan=wage_peak_plan(rows,history,REF,retirement,duration,separate,first,later)
    applied=plan[plan.현재적용]
    forecast=wage_peak_forecast(plan,REF.year+1)
    nxt=forecast.iloc[0]
    cards=[("현재 확정 적용자",len(applied)),("현재 별도정원(가정)",int((applied.정원구분=="별도정원(가정)").sum())),(f"{REF.year+1}년 진입 예상",int(nxt.신규진입)),(f"{REF.year+1}년 정년퇴직 예상",int(nxt.정년퇴직))]
    for c,(label,value) in zip(st.columns(4),cards):c.metric(label,f"{value}명")
    with st.container(border=True):
        st.subheader("향후 5개년 진입 · 별도정원 전환 · 정년퇴직 전망")
        fig=go.Figure()
        for k,color in [("신규진입",BLUE),("별도정원전환",PURPLE),("정년퇴직",PINK)]:
            fig.add_bar(x=forecast.연도.astype(str),y=forecast[k],name=k,marker_color=color,text=forecast[k],textposition="outside",cliponaxis=False,hovertemplate="%{x}년 %{y}명<extra>"+k+"</extra>")
        fig.update_layout(barmode="group",height=365,margin=dict(l=12,r=12,t=30,b=35),legend=dict(orientation="h",y=-.17),yaxis=dict(title="인원(명)",rangemode="tozero",dtick=1),paper_bgcolor="white",plot_bgcolor="white")
        st.plotly_chart(fig,use_container_width=True,key="wp_forecast_chart")
        st.dataframe(forecast,hide_index=True,use_container_width=True)
        st.caption("등록된 예정 발령 및 가상 연령 기반의 추정입니다. 알려진 조기퇴직 예정일 이후의 모형 전환·정년퇴직은 집계하지 않습니다. 신규 채용 등 미등록 미래 변동은 반영하지 않습니다.")
    t1,t2,t3=st.tabs(["현재 적용자", "향후 진입 및 정년퇴직", "연차별 운영기준(가정)"])
    fields=["직원코드","직급","진입일","진입구분","적용연차","정원구분","가상감액률","별도정원전환일","정년퇴직예상일"]
    with t1:
        st.caption("현재 확정 임금피크제 발령이 유효한 가상 재직자만 표시합니다.")
        st.dataframe(applied[fields],hide_index=True,use_container_width=True)
    with t2:
        years=list(range(REF.year+1,REF.year+6))
        selected=st.selectbox("전망 연도",years,key="wp_select_year")
        def match_year(v):return pd.notna(v) and v.year==selected
        focus=plan[plan.진입일.map(match_year)|plan.별도정원전환일.map(match_year)|plan.정년퇴직예상일.map(match_year)]
        st.dataframe(focus[["직원코드","직급","가상연령","진입구분","진입일","별도정원전환일","정년퇴직예상일"]].sort_values("진입일"),hide_index=True,use_container_width=True)
        if focus.empty:st.caption("선택 연도에 해당하는 가상 대상자가 없습니다.")
        missing=plan[plan.진입구분=="미등록 후보"]
        if not missing.empty:
            with st.expander("기준일 현재 미등록 추정 후보"):
                st.dataframe(missing[["직원코드","직급","진입일","정년퇴직예상일"]],hide_index=True,use_container_width=True)
    with t3:
        st.dataframe(pd.DataFrame([dict(적용연차=f"{i}년차",가상감액률=f"{first if i==1 else later:.1f}%",정원구분="별도정원(가정)" if i>=separate else "일반정원(가정)") for i in range(1,duration+1)]),hide_index=True,use_container_width=True)
        st.info("임금 감액률과 현원(FTE) 산정은 별개입니다. 감액률을 현원에 곱하지 않으며, 실제 경영평가 또는 급여를 변경하지 않습니다.")
    st.caption("인사관리에서 등록한 임금피크제 발령은 이 화면과 기존 인사일정에서 조회됩니다. 모형이 예측한 진입·전환·정년퇴직일은 확정 발령으로 저장되지 않습니다. 공개판 전용 가상 기준이며 실제 규정이 아닙니다.")


# All amounts below are fabricated, in millions of KRW (백만원).
PREV_PAY=[195,196,198,195,199,200,201,202,201,203,205,205]
CURR_PAY=[198,201,202,203,201,204,204,205,206,207,208]

def labor_forecast(previous, accumulated, december, adjustment_previous, adjustment_current, target):
    base=sum(previous)+adjustment_previous
    final=sum(accumulated)+december+adjustment_current
    if base<=0:raise ValueError("전년도 비교 기준액이 0보다 커야 합니다.")
    if final<0:raise ValueError("당해연도 전망 기준액이 음수입니다.")
    limit=base*(1+target/100)
    return dict(base=base,final=final,rate=(final/base-1)*100,limit=limit,headroom=limit-final,dec_limit=limit-sum(accumulated)-adjustment_current)


def labor_cost_panel():
    with st.container(border=True):
        st.subheader("총인건비 인상률 전망")
        st.caption("2026년 연말 시나리오 · 단위: 백만원 · 급여액 및 목표율은 모두 가상 값")
        a,b=st.columns(2)
        target=a.number_input("가상 목표 인상률(%)",min_value=0.0,max_value=20.0,value=3.0,step=.1,key="labor_target")
        december=b.number_input("12월 예상 인건비(백만원)",min_value=0.0,max_value=5000.0,value=209.0,step=1.0,key="labor_dec")
        with st.expander("비교 기준 조정액 및 전망 범위 설정"):
            a,b,c=st.columns(3)
            adj_prev=a.number_input("전년도 조정 순액(백만원)",min_value=-2000.0,max_value=2000.0,value=0.0,step=1.0,key="labor_adj_prev")
            adj_curr=b.number_input("당해연도 조정 순액(백만원)",min_value=-2000.0,max_value=2000.0,value=0.0,step=1.0,key="labor_adj_curr")
            variation=c.number_input("12월 전망 변동폭(±%)",min_value=0.0,max_value=50.0,value=5.0,step=1.0,key="labor_variation")
            st.caption("조정 순액은 비교 기준에 가산 또는 차감할 가상 순액입니다. 실제 항목별 제외·조정, 위반 이력 등에 따른 공식 산식은 아직 적용하지 않았습니다.")
        try:r=labor_forecast(PREV_PAY,CURR_PAY,december,adj_prev,adj_curr,target)
        except ValueError as e:st.error(str(e));return
        a,b,c,d=st.columns(4)
        a.metric("전년도 비교 기준액",fmt(r['base']))
        b.metric("연간 조정 전망액",fmt(r['final']))
        c.metric("인상률 전망",fmt(r['rate'])+"%",delta=f"목표 대비 {fmt(r['rate']-target)}%p",delta_color="off")
        d.metric("목표 대비 여유액",fmt(r['headroom']),delta="가상 목표 이내" if r['headroom']>=0 else "가상 목표 초과",delta_color="off")
        st.caption(f"1~11월 가상 누적 {fmt(sum(CURR_PAY))}백만원 · 12월 예상 {fmt(december)}백만원 · 목표 충족 시 12월 최대 {fmt(r['dec_limit'])}백만원 (음수면 잔여 지출 없이도 초과)")
        months=[f"{m}월" for m in range(1,13)]
        fig=go.Figure()
        fig.add_bar(x=months,y=PREV_PAY,name="전년도 가상 인건비",marker_color=BLUE,hovertemplate="%{y:,.2f}백만원<extra></extra>")
        fig.add_bar(x=months,y=CURR_PAY+[december],name="당해연도 가상 인건비·전망",marker_color=[PINK]*11+[GOLD],hovertemplate="%{y:,.2f}백만원<extra></extra>")
        fig.update_layout(barmode="group",height=320,yaxis_title="백만원",margin=dict(l=10,r=10,t=12,b=35),legend=dict(orientation="h",y=-.2),paper_bgcolor="white",plot_bgcolor="white")
        st.plotly_chart(fig,use_container_width=True,key="labor_monthly_chart")
        st.caption("금색 12월은 예측값입니다. 월별 막대는 조정 전 가상 비교용 금액입니다.")
        st.markdown("**연말 시나리오 비교**")
        cases=[]
        for label,amount in [("낮은 지출",december*(1-variation/100)),("기준 전망",december),("높은 지출",december*(1+variation/100))]:
            try:x=labor_forecast(PREV_PAY,CURR_PAY,amount,adj_prev,adj_curr,target)
            except ValueError:continue
            cases.append(dict(시나리오=label,**{"12월 예상(백만원)":fmt(amount),"연간 전망(백만원)":fmt(x['final']),"인상률 전망":fmt(x['rate'])+"%","목표 대비 여유(백만원)":fmt(x['headroom']),"목표 기준":"이내" if x['headroom']>=0 else "초과"}))
        st.dataframe(pd.DataFrame(cases),hide_index=True,use_container_width=True)
        st.caption("시연 산식: 비교 기준액 = 전년도 가상 합계 + 전년도 조정 순액; 연간 전망액 = 1~11월 가상 누적 + 12월 전망 + 당해연도 조정 순액; 인상률 = (연간 전망액 ÷ 비교 기준액 − 1) × 100. 실제 2026년 경영평가 산정 및 ERP·급여·임금피크제 산식 자동 연결은 미구현입니다.")


if page=="종합현황":
    a,b=st.columns([3,2]);a.title("인력 종합현황");a.caption("Workforce Overview · 2026")
    with b:refresh_panel()
    count=current.kind.value_counts().reindex(TYPES,fill_value=0); total=len(current)
    with st.container(border=True):
        st.caption("전체 재직인원");st.header(f"{total}명")
        seg="".join(f'<div style="width:{count[k]/max(total,1)*100}%;height:16px;background:{PALETTE[i]}"></div>' for i,k in enumerate(TYPES));st.markdown('<div style="display:flex;overflow:hidden;border-radius:10px">'+seg+'</div>',unsafe_allow_html=True)
        for i,(c,k) in enumerate(zip(st.columns(4),TYPES)):
            c.markdown(f'<span style="color:{PALETTE[i]}">●</span> {k}',unsafe_allow_html=True);c.subheader(f"{count[k]}명");c.caption(f"가상 정원 {QUOTA[k]}명")
    a,b=st.columns(2)
    with a:
        with st.container(border=True):st.subheader("고용형태별 구성");pie(count)
    with b:
        with st.container(border=True):st.subheader("현재 근무상태");bars(current.status.value_counts().reindex(["정상근무","육아휴직","출산전후휴가","단축근로"],fill_value=0),PINK)
    with st.container(border=True):evaluation("home_month")
    with st.container(border=True):
        st.subheader("향후 인사 일정");d=schedules(history);st.dataframe(d[d.일자>REF][["일자","구분"]].head(12),hide_index=True,use_container_width=True)

elif page=="인사관리":
    st.title("인사관리"); k=st.radio("고용형태",["전체"]+TYPES,horizontal=True);scope=current if k=="전체" else current[current.kind==k];ids=set(scope.id)
    for c,(label,v) in zip(st.columns(3),[("재직인원",f"{len(scope)}명"),("평균연령",f"{scope.age.mean():.1f}세"),("평균근속",f"{scope.tenure.mean():.1f}년")]):c.metric(label,v)
    a,b=st.columns(2)
    with a:st.subheader("고용형태별 구성");pie(scope.kind.value_counts());st.subheader("연령대별 구성");bars(pd.cut(scope.age,[0,29,39,49,59,100],labels=["20대 이하","30대","40대","50대","60대 이상"]).value_counts(sort=False),PINK)
    with b:st.subheader("직급별 구성");bars(scope.grade.value_counts());st.subheader("근속연수별 구성");bars(pd.cut(scope.tenure,[0,1,3,5,10,100],right=False,labels=["1년 미만","1~3년","3~5년","5~10년","10년 이상"]).value_counts(sort=False),PURPLE)
    st.subheader("주요 인사제도 운영현황")
    groups=[("육아휴직",["육아휴직"]),("육아기 근로시간 단축",[SHORT[0]]),("모성보호",MAT),("임금피크제",["임금피크제"])]
    for c,(name,kinds) in zip(st.columns(4),groups):c.metric(name,f"{len({e['id'] for e in history if e['id'] in ids and e['kind'] in kinds and active(e,REF,history)})}명")
    for tab,(name,kinds) in zip(st.tabs([x[0] for x in groups]),groups):
        with tab:
            table=history_table(history);table=table[table.직원코드.isin(ids)&table.변동구분.isin(kinds)];st.dataframe(table,hide_index=True,use_container_width=True)
            if name=="임금피크제":st.caption("등록된 일정만 표시 · 실제 기관별 임금피크제 규정 미연계")
    st.subheader("2026년 인사관리 실적")
    event_rows=[dict(구분=e["kind"],고용형태=next(r["kind"] for r in rows if r["id"]==e["id"])) for e in history if e["start"].year==2026 and e["start"]<=REF and e["state"]=="확정" and (k=="전체" or next(r["kind"] for r in rows if r["id"]==e["id"])==k)]
    if event_rows:
        t=pd.crosstab(pd.DataFrame(event_rows).구분,pd.DataFrame(event_rows).고용형태).reindex(columns=TYPES,fill_value=0);t["합계"]=t.sum(axis=1);st.dataframe(t,use_container_width=True)
    st.caption("발령 건수 · 서로 다른 제도 이용자는 중복 가능")
    st.divider();st.subheader("인사변동 직접 등록 (가상 직원 전용)");kind=st.selectbox("변동구분",KINDS)
    with st.form("register"):
        a,b=st.columns(2);emp=a.selectbox("가상 직원코드",[r["id"] for r in rows]);start=b.date_input("적용일",st.session_state.get("hr_register_date",REF));end=st.date_input("종료일",st.session_state.get("hr_register_date",REF)+timedelta(days=30)) if kind in PERIOD else None;grade=st.selectbox("변경 직급",GRADES) if kind=="승진" else "";hours=st.number_input("주당 근로시간",min_value=1,max_value=40,value=30) if kind in SHORT else None;state=st.radio("상태",["확정","예정"],horizontal=True)
        if st.form_submit_button("등록"):
            if end and end<start:st.error("종료일이 시작일보다 빠릅니다.")
            elif any(e["id"]==emp and e["kind"]==kind and e["start"]==start for e in history):st.error("동일 발령 중복")
            elif kind=="복직" and not any(e["id"]==emp and e["kind"] in ["육아휴직","출산전후휴가"] and e["start"]<start and active(e,start-timedelta(days=1),history) for e in history):st.error("연결 가능한 휴직 이력이 없습니다.")
            else:st.session_state.manual.append(ev(emp,kind,start,end,grade,hours,state));st.rerun()
    st.dataframe(history_table(history),hide_index=True,use_container_width=True);st.caption("입력은 현재 세션에만 저장되며 실제 ERP에 기록되지 않습니다.")

elif page=="인사일정":
    st.title("인사일정")
    st.caption("HR Calendar · 인사변동 연계 · 가상 데이터")
    # 기존 인사관리 이력과 명부를 이용해 달력용 일정을 구성합니다.
    d=schedules(history).copy()
    roster_events=[]
    existing=set(zip(d["일자"],d["직원코드"],d["구분"]))
    for r in rows:
        for dt,label in [(r["hire"],"신규임용"),(r["exit"],"퇴직")]:
            if dt and (dt,r["id"],label) not in existing:
                roster_events.append(dict(일자=dt,직원코드=r["id"],구분=label,상태="확정" if dt<=REF else "예정"))
    if roster_events:
        d=pd.concat([d,pd.DataFrame(roster_events)],ignore_index=True)
    d=d.sort_values(["일자","구분","직원코드"]).drop_duplicates(["일자","직원코드","구분","상태"])
    staff=pd.DataFrame(rows).set_index("id")
    d["고용형태"]=d["직원코드"].map(staff["kind"])
    def cal_group(label):
        if "복직" in label:return "복직"
        if "종료" in label and label!="계약종료":return "제도 종료"
        if label=="육아휴직":return "육아휴직"
        if label in SHORT:return "단축근로"
        if label in MAT:return "모성보호"
        if label=="임금피크제":return "임금피크제"
        if label=="승진":return "승진"
        if label=="신규임용":return "신규임용"
        if label in ["퇴직","계약종료"]:return "퇴직·계약종료"
        return "기타"
    colors={"육아휴직":"#F7CAC9","복직":"#C5D8CE","단축근로":"#D8E4F7","모성보호":"#FBE3EA","임금피크제":"#F3DFC0","승진":"#92A8D1","신규임용":"#DDEBE2","퇴직·계약종료":"#D8CFE8","제도 종료":"#E3E8EF","기타":"#E8EAF0"}
    d["분류"]=d["구분"].map(cal_group)
    # Date navigator and agenda are independently implemented; no Excel/VBA code is embedded.
    st.markdown("""<style>
    .hr-date-card {background:#E9EEF7;color:#344054;border-radius:16px;padding:20px;text-align:center;margin-bottom:10px;}
    .hr-date-card .day {font-size:66px;font-weight:750;line-height:1.15;color:#536D9B;}
    .hr-date-card .day-detail {font-size:14px;color:#667085;}
    .st-key-hr_mini_calendar [data-testid="stButton"] button {min-height:37px;border-radius:7px;white-space:nowrap;padding:3px;font-size:13px;}
    .st-key-hr_mini_calendar [data-testid="stButton"] button[kind="primary"]{background:#536D9B;color:white;border-color:#536D9B;}
    .hr-agenda-row{border-left:5px solid #92A8D1;background:white;border-radius:8px;padding:12px 14px;margin:6px 0;color:#344054;}
    .hr-agenda-meta{font-size:12px;color:#667085;margin-top:4px;}
    </style>""",unsafe_allow_html=True)
    if "hr_daily_date" not in st.session_state:
        st.session_state.hr_daily_date=date(2026,12,5)
    if "hr_daily_notes" not in st.session_state:
        st.session_state.hr_daily_notes=[]
    years=list(range(min(2026,min(t.year for t in d["일자"])),max(2031,max(t.year for t in d["일자"]))+1))
    def choose(dt):
        if dt.year not in years:return
        st.session_state.hr_daily_date=dt
        st.session_state.hr_daily_year=dt.year
        st.session_state.hr_daily_month=dt.month
    def move_day(delta):
        choose(st.session_state.hr_daily_date+timedelta(days=delta))
    def move_month(delta):
        dt=st.session_state.hr_daily_date
        y,m=divmod(dt.year*12+dt.month-1+delta,12)
        if y in years:choose(date(y,m+1,min(dt.day,calendar.monthrange(y,m+1)[1])))
    def jump_month(y,m):
        choose(date(y,m,1))
    def change_month():
        y=st.session_state.hr_daily_year;m=st.session_state.hr_daily_month
        choose(date(y,m,min(st.session_state.hr_daily_date.day,calendar.monthrange(y,m)[1])))
    def remove_note(dt,kind):
        st.session_state.hr_daily_notes=[n for n in st.session_state.hr_daily_notes if n!=(dt,kind)]
    if "hr_daily_year" not in st.session_state:
        choose(st.session_state.hr_daily_date)
    chosen=st.session_state.hr_daily_date
    y,m=chosen.year,chosen.month
    a,b=st.columns([1,2])
    employment=a.selectbox("고용형태",["전체"]+TYPES,key="daily_employment")
    kinds=b.multiselect("인사일정 유형 (미선택: 전체)",list(colors),key="daily_kinds")
    filtered=d.copy()
    if employment!="전체":filtered=filtered[filtered["고용형태"]==employment]
    if kinds:filtered=filtered[filtered["분류"].isin(kinds)]
    # Work reminders are separate from official HR events and do not change workforce counts.
    notes=st.session_state.hr_daily_notes
    annual=filtered[filtered["일자"].map(lambda t:t.year==y)]
    month=annual[annual["일자"].map(lambda t:t.month==m)]
    monthly_notes=[n for n in notes if n[0].year==y and n[0].month==m]
    for c,(label,value) in zip(st.columns(4),[("월간 인사일정",len(month)),("확정",int((month["상태"]=="확정").sum())),("예정",int((month["상태"]=="예정").sum())),("업무 일정",len(monthly_notes))]):
        c.metric(label,f"{value}건")
    left,right=st.columns([1,1.65],gap="large")
    day_rows=filtered[filtered["일자"]==chosen]
    day_notes=[n for n in notes if n[0]==chosen]
    weekday=["월요일","화요일","수요일","목요일","금요일","토요일","일요일"][chosen.weekday()]
    with left:
        with st.container(border=True):
            a,b,c=st.columns([1,1.3,1])
            a.button("◀ 하루",key="daily_prev",on_click=move_day,args=(-1,),use_container_width=True)
            b.button("기준일",key="daily_today",on_click=choose,args=(REF,),use_container_width=True)
            c.button("하루 ▶",key="daily_next",on_click=move_day,args=(1,),use_container_width=True)
            st.markdown(f'<div class="hr-date-card"><div>{y}년 {m}월</div><div class="day">{chosen.day:02d}</div><div>{weekday}</div><div class="day-detail">인사일정 {len(day_rows)}건 · 업무 {len(day_notes)}건</div></div>',unsafe_allow_html=True)
            a,b=st.columns(2)
            a.button("◀ 이전 달",on_click=move_month,args=(-1,),key="daily_prev_month",use_container_width=True)
            b.button("다음 달 ▶",on_click=move_month,args=(1,),key="daily_next_month",use_container_width=True)
            a,b=st.columns(2)
            a.selectbox("연도",years,key="hr_daily_year",on_change=change_month)
            b.selectbox("월",list(range(1,13)),format_func=lambda n:f"{n}월",key="hr_daily_month",on_change=change_month)
            st.caption("날짜 선택 · 점은 등록 일정이 있는 날")
            with st.container(key="hr_mini_calendar"):
                for c,w in zip(st.columns(7,gap="small"),["월","화","수","목","금","토","일"]):
                    c.markdown(f'<div style="text-align:center;font-size:12px;color:{"#A64949" if w=="일" else "#536D9B" if w=="토" else "#344054"};font-weight:650">{w}</div>',unsafe_allow_html=True)
                for week in calendar.Calendar(firstweekday=0).monthdayscalendar(y,m):
                    for c,day in zip(st.columns(7,gap="small"),week):
                        if not day:continue
                        dt=date(y,m,day); count=int((month["일자"]==dt).sum())+sum(n[0]==dt for n in monthly_notes)
                        c.button(str(day)+(" ·" if count else ""),key=f"daily_date_{dt}",type="primary" if dt==chosen else "secondary",on_click=choose,args=(dt,),help=f"{dt.isoformat()} · {count}건",use_container_width=True)
            st.caption("필터에 해당하는 인사일정과 별도 업무 일정에 점을 표시합니다.")
    with right:
        with st.container(border=True):
            st.subheader(f"{chosen:%Y.%m.%d}  {weekday}")
            st.caption(f"선택일의 인사 발령 {len(day_rows)}건 · 업무 일정 {len(day_notes)}건")
            st.markdown("**인사 발령 및 제도 일정**")
            if day_rows.empty:st.info("선택일에 해당하는 인사일정이 없습니다.")
            else:
                for _,r in day_rows.iterrows():
                    color=colors[r["분류"]]
                    st.markdown(f'<div class="hr-agenda-row" style="border-color:{color}"><strong>{escape(str(r["구분"]))}</strong><div class="hr-agenda-meta">{escape(str(r["직원코드"]))} · {escape(str(r["고용형태"]))} · {escape(str(r["상태"]))}</div></div>',unsafe_allow_html=True)
            if st.button("인사변동 등록 메뉴로 이동",key="daily_hr_register",use_container_width=True):
                st.session_state.hr_register_date=chosen;st.session_state.page="인사관리";st.rerun()
            st.divider();st.markdown("**업무 일정**")
            if not day_notes:st.caption("등록된 업무 일정이 없습니다.")
            for i,(_,kind) in enumerate(day_notes):
                a,b=st.columns([4,1]);a.write(kind);b.button("삭제",key=f"daily_del_{chosen}_{i}",on_click=remove_note,args=(chosen,kind))
            choices=["급여 업무 확인","인사발령 검토","복직 예정 확인","계약만료 점검","정·현원 검증","경영평가 자료 점검","복리후생 일정 확인"]
            with st.form("daily_note_form",clear_on_submit=True):
                kind=st.selectbox("시연용 업무 일정",choices)
                repeat=st.checkbox("선택 연도 매월 같은 일자에 일괄 등록")
                if st.form_submit_button("업무 일정 등록",use_container_width=True):
                    dates=[date(y,i,chosen.day) for i in range(1,13) if chosen.day<=calendar.monthrange(y,i)[1]] if repeat else [chosen]
                    existing=set(st.session_state.hr_daily_notes)
                    added=[(dt,kind) for dt in dates if (dt,kind) not in existing]
                    st.session_state.hr_daily_notes.extend(added)
                    st.session_state.hr_daily_result=f"신규 {len(added)}건 등록 · 중복 {len(dates)-len(added)}건 제외"
                    st.rerun()
            if "hr_daily_result" in st.session_state:st.success(st.session_state.pop("hr_daily_result"))
            st.caption("업무 일정은 현재 브라우저 세션에만 저장됩니다. 인사발령 및 경영평가 수치를 수정하지 않습니다.")
    st.subheader(f"{y}년 월별 일정 탐색")
    st.caption("월을 선택하면 해당 월 1일로 이동합니다. 인사일정은 조회 필터를 따릅니다.")
    for start_month in (1,5,9):
        for c,n in zip(st.columns(4),range(start_month,start_month+4)):
            count=int(annual["일자"].map(lambda t:t.month==n).sum())+sum(dt.year==y and dt.month==n for dt,_ in notes)
            c.button(f"{n}월 · {count}건",key=f"daily_jump_{y}_{n}",on_click=jump_month,args=(y,n),type="primary" if n==m else "secondary",use_container_width=True)
    with st.expander(f"{m}월 전체 인사일정 · {len(month)}건",expanded=False):
        st.dataframe(month[["일자","직원코드","고용형태","구분","상태"]],hide_index=True,use_container_width=True)
    with st.expander(f"{m}월 전체 업무 일정 · {len(monthly_notes)}건",expanded=False):
        st.dataframe(pd.DataFrame(sorted(monthly_notes),columns=["일자","업무 일정"]),hide_index=True,use_container_width=True)
    st.caption("가상 인사일정만 사용합니다. 인사관리 등록 및 모의 ERP 갱신과 연계되며, 자동 복직 예정은 실제 복직과 구분합니다. 공휴일은 별도로 반영하지 않았습니다.")

elif page=="경영평가 계량지표 관리":
    st.title(page)
    with st.container(border=True):evaluation("eval_month")
    st.subheader("당해연도 인사변동 내역"); t=history_table(history);t=t[t.적용일.map(lambda d:d.year==2026)];a,b,c=st.columns(3);m=a.selectbox("월",["전체"]+list(range(1,13)));g=b.selectbox("직급",["전체"]+sorted(t.직급.unique().tolist()));k=c.selectbox("변동구분",["전체"]+sorted(t.변동구분.unique().tolist()));
    if m!="전체":t=t[t.월==m]
    if g!="전체":t=t[t.직급==g]
    if k!="전체":t=t[t.변동구분==k]
    st.dataframe(t,hide_index=True,use_container_width=True)
    labor_cost_panel()
    a,b=st.tabs(["3-2 평균인원 참고", "3-3 누적차 참고"])
    with a:
        st.caption("가상 월말 현원 예시 · 2025 교육자료의 연간 평균은 소수 둘째 자리에서 반올림(첫째 자리까지). 2026 적용기준 미확정.")
        vals=[]
        for g in GRADES:
            values=[]
            for m in range(1,13):
                d=snapshot(rows,history,date(2026,m,calendar.monthrange(2026,m)[1]),m==12);values.append(float(d[(d.kind=="정규직")&(d.grade==g)].fte.sum()))
            vals.append({"직급":g,**{f"{i+1}월":fmt(v) for i,v in enumerate(values)},"연간 평균(예정 포함)":str((sum(Decimal(str(v)) for v in values)/Decimal(12)).quantize(Decimal("0.1"),rounding=ROUND_HALF_UP))})
        st.dataframe(pd.DataFrame(vals),hide_index=True,use_container_width=True)
    with b:
        st.info("공식 3-3 누적차는 상위 직급부터 누적 정원 − 누적 현원 + 누적 인정복직자입니다. 이 공개판은 인정복직 여부·직급별 정원 및 근속승진 기준을 확보하지 않아 공식 지표를 산출하지 않습니다.")
        st.dataframe(monthly.assign(환산현원=monthly.환산현원.map(fmt),단순차=monthly.단순차.map(fmt)).rename(columns={"月":"월"}),hide_index=True,use_container_width=True)

elif page=="사업별 인력":
    st.title(page); quotas={"사업 A":18,"사업 B":12,"사업 C":10}; t=current[current.kind=="기간제"].business.value_counts();st.dataframe(pd.DataFrame([{"사업":k,"가상 예산정원":v,"현원":int(t.get(k,0)),"차이":v-int(t.get(k,0))} for k,v in quotas.items()]),hide_index=True,use_container_width=True)
elif page=="임금피크제 관리":
    wage_peak_page()
elif page=="급여관리":
    st.title(page);st.info("가상 총인건비 전망은 경영평가 계량지표 관리 메뉴에서 확인할 수 있습니다. 실제 급여대장 및 공식 산식 연계는 후속 개발 범위입니다.")
elif page=="AI 분석":
    st.title(page);st.info("AI 분석 및 보고서 자동화는 후속 개발 범위입니다. 이 공개판은 AI 또는 ERP 서버에 접속하지 않습니다.")
elif page=="데이터 관리":
    st.title(page);refresh_panel();st.subheader("가상 명부 검증");validate(rows);st.success("가상 직원코드 중복 및 기본 형식 검사 통과");st.caption("공개판에서는 실제 인사자료 업로드를 지원하지 않습니다.");st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
else:
    st.title("설정");st.dataframe(pd.DataFrame({"고용형태":TYPES,"가상 정원":[QUOTA[k] for k in TYPES]}),hide_index=True);st.caption("기준일: 2026-11-30 · 실제 기관 규정 미연계 · 화면 및 계산 시연용")
    if st.button("가상 시연 초기화"):
        for k in ["source","updated","manual","refresh_time","change_log","page"]:st.session_state.pop(k,None)
        st.rerun()

st.divider();st.caption("HR Control Tower 2.0 | PUBLIC DEMO | 완전 합성 데이터 | 실제 업무 사용 및 공식 경영평가 산출 금지")
