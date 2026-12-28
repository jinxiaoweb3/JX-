"""Manual research panel. Public data only, no strategy or order callbacks."""
import time
from tkinter.scrolledtext import ScrolledText
import desktools as ui
import pulse,quant

def research(key):
    symbol,market,period,demo=key
    api=pulse.API('paper')
    if demo and market=='UM':api.base='https://demo-fapi.binance.com'
    step=int(period[:-1])*60000
    try:
        end=api.call('time',coin=market=='CM')['serverTime']//step*step
        args=dict(coin=market=='CM',interval=period,limit=499,endTime=end-1)
        rows=quant.parse(api.call('klines',symbol=symbol,**args),end,step)
        stamp=time.strftime('%Y-%m-%d %H:%M',time.localtime(end/1000))
        report=quant.report(rows)
        ref='BTCUSDT' if market=='UM' else 'BTCUSD_PERP'
        linkage=''
        if symbol!=ref:
            try:
                other=quant.parse(api.call('klines',symbol=ref,**args),end,step)
                linkage='\n'+quant.link(rows,other)
            except Exception as error:linkage='\nBTC 联动不可用 · '+pulse.failure(error)
        return f'{stamp} 本机时间  ·  {len(rows)} 根已收盘{linkage}\n\n'+report
    except Exception as error:
        return str(error) if isinstance(error,ValueError) and str(error).startswith(('不足','时间不','K 线')) else pulse.failure(error)

def open_panel(chart):
    key=chart.request()
    if not key:return
    s,g,p,demo=key
    w=ui.dialog(chart.ui,f'{s}   {p}   ·   AI 量化研究   ·   '+('测试网' if demo and g=='UM' else '主网'))
    ui.label(w,'只读研究，不触发交易。每次分析独立训练，历史结果不能保证未来收益。')
    w.geometry(f'{min(760,w.winfo_screenwidth()-60)}x{min(680,w.winfo_screenheight()-100)}')
    def show(text):
        box.config(state='normal')
        box.delete('1.0','end')
        box.insert('end',text or '计算未完成，请稍后重试')
        box.config(state='disabled')
    def start():
        show('正在核对已收盘 K 线并训练模型…')
        ui.background(w,button,lambda:research(key),show)
    button=ui.ttk.Button(w,text='重新分析',command=start)
    button.pack(anchor='e',pady=5)
    box=ScrolledText(w,bg=ui.CARD,fg=ui.TEXT,font=(ui.FONT,11),padx=15,pady=12,wrap='char',spacing3=4,relief='flat')
    box.pack(fill='both',expand=True)
    start()
