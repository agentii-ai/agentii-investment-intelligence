const fs=require('node:fs'),path=require('node:path');
const prepare=require('./prepare.js');
const read=f=>fs.readFileSync(f,'utf8').replace(/^\uFEFF/,'');
function generate(src){
 const db=prepare(src);
 const body=read(path.join(__dirname,'review.html')).replaceAll('\r\n','\n').replace('@@DATA@@',()=>JSON.stringify(db).replaceAll('<','\\u003c'));
 return {body,db}
}
module.exports=generate;
if(require.main===module){
 try{
  if(!process.argv[2])throw Error('用法：node generate.cjs 输入.json [输出.html]');
  const {db,body}=generate(JSON.parse(read(process.argv[2])));
  let out=process.argv[3]||db.ticker+'_Biotech_Stock_Review_1.0.html';
  if(!/\.html$/i.test(out))throw Error('输出文件需使用 .html 扩展名');
  fs.writeFileSync(out,body,{flag:'wx'});
  console.log(db.ticker,db.events.length+' 条事件',db.daily.series.length+' 个交易日',db.earnings.length+' 季',path.resolve(out))
 }catch(err){console.error(err.message);process.exitCode=1}
}
