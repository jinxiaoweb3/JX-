const fs=require('node:fs');
const source=fs.readFileSync('../JX-Mobile.html','utf8');
if(!source.includes('v'+require('./package.json').version))throw Error('手机版本与页面不匹配');
fs.mkdirSync('www',{recursive:true});
// Bundled, local-only app. WebView blob downloads may not be supported.
fs.writeFileSync('www/index.html',source.replace('<main hidden>', '<main hidden><p class="hint">App 测试版 · 仅模拟 · 后台暂停，卸载前请核实备份已导出</p>').replace('</style>','main{padding-top:calc(18px + env(safe-area-inset-top))}</style>'));
