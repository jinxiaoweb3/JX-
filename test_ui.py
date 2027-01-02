import os,tempfile,time,unittest
from unittest.mock import patch
import tkinter as tk
import pulse
class UITest(unittest.TestCase):
 def test_window(self):
    with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,LOCALAPPDATA=folder):
        import app
        win=tk.Tk()
        ui=app.App(win)
        win.update()
        ui.margin.current(1);ui.lev.set(126);ui.kind.current(1);ui.target.insert(0,'2');ui.count.current(1)
        assert ui.config()==pulse.Settings('CROSSED',0,'pct',2,0)
        ui.accounts['live'].append(('SAMPLE_PRIVATE_KEY',b'SAMPLE_PRIVATE_SECRET'))
        for w in [app.desktools.api(ui,'live'),app.desktools.hooks(ui),app.desktools.sources(ui),app.ruleui.edit(ui,app.BG,app.CARD,app.TEXT,app.GREEN,app.MUTED,app.FONT),app.desktools.help_page(ui),app.desktools.help_page(ui,True)]:
            win.update_idletasks()
            w.destroy()
        ui.study_path=':memory:'
        panel=app.insightui.panel(ui)
        def children(widget):
            for child in widget.winfo_children():
                yield child
                yield from children(child)
        strict=next(c for c in children(panel) if isinstance(c,tk.Checkbutton) and '严格确认' in c.cget('text'))
        strict.invoke()
        self.assertTrue(ui.study.strict and ui.config().ai)
        self.assertFalse(ui.ai.get())
        panel.destroy()
        editor=app.ruleui.edit(ui,app.BG,app.CARD,app.TEXT,app.GREEN,app.MUTED,app.FONT)
        ai=next(c for c in children(editor) if isinstance(c,tk.Checkbutton) and 'AI 确认开单' in c.cget('text'))
        ai.invoke()
        next(c for c in children(editor) if getattr(c,'title',None)=='应用方案').invoke()
        self.assertFalse(ui.study.strict or ui.config().ai)
        ui.study.db.close()
        ui.pause()
        assert ui.pausefile.exists()
        ui.pause()
        assert not ui.pausefile.exists()
        with patch.object(pulse,'run',lambda mode,keys,stop,*args:stop.wait(5)):
            ui.startbtn.invoke()
            win.update()
            assert ui.worker.is_alive()
            ui.session.progress=(30,60,time.monotonic()-10,10)
            ui.progress()
            assert '50%' in ui.scantext.get()
            ui.switch('成交历史')
            ui.switch('市场扫描')
            rid=ui.table.insert('','end',values=('BTCUSD_PERP','CM'))
            ui.table.focus(rid)
            from types import SimpleNamespace
            ui.open_chart(SimpleNamespace(widget=ui.table,keysym='Return'))
            assert ui.chart.key==('BTCUSD_PERP','CM','1m',False)
            ui.chart.busy=True
            win.update()
            from test_stream import series
            ui.chart.rows=series(1,1200)
            win.update()
            ui.chart.draw()
            assert len(ui.chart.points)==79
            ui.chart.zoom(-20)
            assert len(ui.chart.points)==59
            ui.chart.start46=(0,0)
            ui.chart.pan(SimpleNamespace(x=10000))
            assert ui.chart.shift==20 and ui.chart.visible[0]==ui.chart.rows[0]
            ui.chart.zone.set("UTC+0")
            assert ui.chart.stamp46(0).tm_hour==0
            ui.chart.zone.set("UTC+8")
            assert ui.chart.stamp46(0).tm_hour==8
            ui.chart.zoom(0)
            assert len(ui.chart.points)==79 and not ui.chart.shift
            ui.chart.period.set('15m')
            ui.chart.request()
            assert not ui.chart.rows
            ui.switch('当前持仓')
            ui.files=[app.BASE/'example.json']
            trade=dict(tag='sample',d=1,lev=2,q='1',entry=10.,symbol='S',tp='11',sl='9',phase='paper')
            pulse.update_quote(trade,10.5)
            ui.session.funding['S']=dict(symbol='S',time=int(time.time()*1000),markPrice=10,lastFundingRate=.001,nextFundingTime=int(time.time()*1000)+90000)
            ui.portfolio([dict(pos=trade)])
            tree=ui.charts['当前持仓']
            assert tree.item('sample','tags')==('gain',)
            assert float(tree.set('sample','预计收付(U)'))==-.01
            tree.selection_set('sample')
            with patch('app.messagebox.askyesno',return_value=True):
                ui.flat.invoke()
                ui.flat.invoke()
                assert ui.session.commands.qsize()==1
            ui.files=[]
            ui.stopbtn.invoke()
            ui.worker.join(2)
            assert not ui.worker.is_alive()
            ui.tick()
        if os.environ.get('CAPTURE'):
            import subprocess
            win.update()
            subprocess.run(['import','-window','root','../view.png'])
        ui.slots.current(3)
        ui.budget.delete(0,'end')
        ui.budget.insert(0,'0.32')
        ui.losslimit.delete(0,'end')
        ui.losslimit.insert(0,'1.50')
        ui.mode.set('真实交易')
        ui.only.set(True)
        ui.lev.event_generate('<Button-1>',x=14,y=15)
        assert ui.lev.get()==1
        ui.lev.event_generate('<Button-1>',x=212,y=15)
        assert ui.lev.get()==126
        ui.exitbox.current(2)
        assert ui.config().exit_minutes==30
        ui.lev.set(15)
        ui.fixed.insert(0,'1.5')
        assert ui.config().fixed==1.5
        group=app.desktools.sources(ui)
        details=app.desktools.coverage_window(ui,group,[('ABCUSDT','UM','PERPETUAL','50×','已匹配')],'test')
        win.update_idletasks()
        details.destroy()
        group.destroy()
        original=ui.config()
        ui.close()
        import json
        saved=json.loads((app.BASE/'preferences.json').read_text())
        assert 'secret' not in saved and 'keys' not in saved and 'SAMPLE_PRIVATE' not in str(saved)
        win=tk.Tk()
        ui=app.App(win)
        win.update()
        assert ui.worker is None and ui.config()==original
        assert ui.mode.get()=='真实交易' and ui.only.get() and ui.count.get()=='2'
        assert ui.lev.get()==15 and ui.slots.get()=='4'
        ui.close()
        import logging
        logging.shutdown()
if __name__=='__main__':unittest.main()
