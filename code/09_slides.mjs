// 由 09_build_ppt.py 调用，数据与文案对应当前答辩版本。
import { pathToFileURL } from 'node:url'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { homedir } from 'node:os'

async function loadArtifactTool() {
  const override = process.env.ARTIFACT_TOOL_PATH
  if (override) return import(pathToFileURL(override).href)
  try {
    return await import('@oai/artifact-tool')
  } catch (err) {
    const bundled = join(homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs')
    if (!existsSync(bundled)) throw err
    return import(pathToFileURL(bundled).href)
  }
}
const {Presentation, PresentationFile} = await loadArtifactTool()
const work = process.argv[2]
import fs from 'node:fs'
const p=Presentation.create({slideSize:{width:1280,height:720}}), navy='#102D42',teal='#00796F',light='#71E4CD',gray='#405F70',rust='#B54622',white='#FFFFFF',font='Microsoft YaHei'
let s,i=0,dark,script='# 第 15 组　四人答辩讲稿\n\n建议用 8 分 50 秒讲解，另留 70 秒在第 14 页操作系统。\n'
let team=['彭奕尊　2453417','徐佳咏　2450313','刘梓涵　2454156','唐独彪　2456179']
function txt(x,y,w,h,str,sz=26,c=dark?white:navy,b=false){
let o=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}})
o.text=str;o.text.style={typeface:font,fontSize:Math.round(sz*(sz>=44?.84:.89)),color:c,bold:b,verticalAlignment:'middle',alignment:'left',wrap:'square',autoFit:'none',insets:{left:0,right:0,top:0,bottom:0}};return o}
function page(t,sub,note,src,ink=false){
i++;dark=ink;s=p.slides.add();s.background.fill=ink?navy:'#FAFCFD'
if(i>1){
txt(68,40,1150,76,t,44,ink?white:navy,true).name='Title'
txt(70,119,1150,52,sub,25,ink?light:gray).name='Subtitle'
}
let who=i<=6?0:i<=10?1:i<=13?2:3
if([1,7,11,14].includes(i))script+='\n## '+team[who]+'\n'
script+='\n### P'+i+'　'+t+'\n\n'+note+'\n'
s.speakerNotes.textFrame.setText(note+'\n\n资料来源　'+src)
}
function big(x,y,k,v,w=500){txt(x,y,w,91,k,68,dark?light:teal,true);txt(x,y+94,w,93,v,26,dark?white:gray)}
function body(y,k,v){txt(796,y,425,60,k,32,teal,true);txt(796,y+62,420,106,v,25,gray)}
function chart(cats,vals,unit,series='PM2.5',multi=null){
txt(70,199,680,43,unit,22,gray,true)
let spec={typeface:font,fontSize:20,fill:navy,bold:true}
s.charts.add('bar',{position:{left:57,top:257,width:670,height:350},categories:cats,series:multi||[{name:series,values:vals,fill:teal}],hasLegend:!!multi,legend:{position:'bottom',textStyle:spec},barOptions:{direction:'column',grouping:'clustered',gapWidth:65},dataLabels:{showValue:true,position:'outEnd',textStyle:spec},xAxis:{textStyle:spec},yAxis:{min:0,max:Math.ceil(1.25*Math.max(...(multi?multi.flatMap(a=>a.values):vals))),textStyle:{...spec,fontSize:16},majorGridlines:{fill:'#DDE7E9',width:1,style:'solid'}}})
}
function table(rows,widths,y=193,rh=65){
let tb=s.tables.add({left:70,top:y,width:widths.reduce((a,b)=>a+b),height:rows.length*rh,rows:rows.length,columns:widths.length,columnWidths:widths,values:rows})
tb.borders.assign({fill:white,width:2,style:'solid'})
rows.forEach((r,j)=>{tb.rows[j].height=rh;r.forEach((v,k)=>{let c=tb.getCell(j,k);c.fill=j?(j%2?'#E8F2F3':'#F1F6F7'):navy;c.text.style={typeface:font,fontSize:21,bold:!j||!k,color:j?navy:white,alignment:k&&/^[+0-9−,.]+$/.test(v)?'right':'left',verticalAlignment:'middle'};c.margins={left:15,right:15,top:6,bottom:6}})})}
let src='项目报告第 ',metrics='outputs/metrics/'
page('北京 PM2.5 的变化与次日预警','','各位老师好，我们是第十五组。我们用了北京十二个监测站的四年数据。先请大家看一个有点反常的现象。', 'UCI Beijing Multi-Site Air Quality，https://doi.org/10.24432/C5RK5G',true)
txt(78,55,1100,55,'统计分析与建模期末答辩　　第 15 组',25,light)
txt(74,158,1150,110,'北京 PM2.5 的变化与次日预警',68,white,true).name='Title'
txt(79,283,1100,64,'2013 年 3 月至 2017 年 2 月，北京 12 个监测站的观测结果',31,'#C1DCE6')
for(let j=0;j<4;j++)txt(80+j%2*505,507+Math.floor(j/2)*61,480,58,team[j],27,white)
txt(80,372,1100,60,'同日气象分析、长期趋势估计与次日重污染预警',26,light)
page('连续下降两年后，为什么又升高了？','每个观测年度从 3 月开始，到次年 2 月结束','先看左图。十二个站点的平均浓度从八十五点六一路降到七十三，最后一年又升到了七十八点三。看到反弹，很容易怀疑治理是不是失效了。可如果那一年恰好更不利于扩散呢？我们先看看天气和污染的关系，再回头解释这次反弹。',metrics+'obs_year_stats.csv')
chart(['2013–14','2014–15','2015–16','2016–17'],[85.6,81.2,73.0,78.3],'年均 PM2.5 浓度（μg/m³）')
;['什么天气下污染更重？','如果每年的天气相似，\n空气质量还会改善吗？','能提前一天发现重污染吗？'].forEach((q,j)=>txt(768,218+j*137,468,110,q,31,navy,true))
txt(71,622,1146,65,'末年均值从 73.02 升至 78.26 μg/m³。要判断这次反弹的原因，需要先估计天气的影响。',23,gray)
page('一个站点一天的记录怎么算？','每天至少要有 20 个小时的有效观测，才用这一天的浓度评价模型','数据来自 UCI。一个站点一天最多有二十四个小时读数，把它们取平均，就得到一条站点日记录。有效读数太少的日子，我们不把插补值当作真实答案。例如二月二十九日预报三月一日，按三月一日划入测试期，训练时就不会提前看到答案。',metrics+'01_data_prep_summary.json、protocol.py')
table([['数据范围','记录数','用途'],['12 个站的逐小时观测','420,768','计算每天的平均浓度'],['按站点和日期汇总','17,532','保留原始缺失标记'],['有效观测满 20 小时','17,047','作为模型的实测值'],['最后一年的次日测试集','4,251','比较预测与实测的差距']],[439,216,482])
txt(70,538,1140,56,'最后一年共有 363 个有效目标日期。同一天，多个监测站可以分别记录一次。',23,gray)
txt(71,622,1146,65,'按预报目标日划分样本。2016 年 2 月 29 日预测 3 月 1 日，这条记录归入测试集。',23,gray)
page('冬季约每五个站点日就有一个重污染记录','本项目把 PM2.5 日均浓度超过 150 μg/m³ 的站点日记为重污染','冬季的比例为百分之二十点五，夏季只有百分之四点三。空间上也有差异。即使把天气条件放在一起比较，东四和怀柔的污染水平仍然不同。混合效应模型允许每个站有自己的基础水平。它能告诉我们哪里偏高，但不能单凭这些数据认定污染源。',metrics+'season_stats.csv、lmm_station_random_effects.csv')
chart(['春季','夏季','秋季','冬季'],[10.1,4.3,15.4,20.5],'各季节重污染站点日占比（%）','占比（%）')
body(210,'冬季约为夏季的 4.7 倍','冬季的重污染占比为 20.5%，夏季为 4.3%。')
body(420,'站点间也有差别','控制天气等因素后，东四比全网平均水平高约 7.8%，怀柔低约 12.8%。')
txt(71,622,1146,65,'冬季日均浓度为 94.48 μg/m³，夏季为 64.68 μg/m³。站点偏离值来自混合效应模型。',23,gray)
page('风向不同，预测浓度能差多少？','模型比较了两种风向，东西风分量接近零，南北风分量大小相同','我们可以在模型中把风向调换一下。取每秒一米的偏北风和偏南风，把其他气象条件按训练样本平均。图上一个是六十一，另一个是九十八。两者相差接近三十七微克每立方米。这是模型下的比较，不能用来断定某天风向改变一定会造成同样幅度的变化。',metrics+'03_regression_summary.json，wind_tensor_surface')
chart(['偏北风','偏南风'],[61.2,98.1],'模型估计的同日 PM2.5 浓度（μg/m³）')
big(785,233,'36.9 μg/m³','偏南风条件下，预测浓度比偏北风条件下高出约 36.9 μg/m³。',450)
txt(787,449,420,105,'湿度也有影响。图示模型中，相对湿度越高，预测浓度越高。',24,gray)
txt(71,622,1146,65,'南北风分量分别取 −1 和 +1 m/s。模型对其他条件取训练样本平均，实际单日差异可能不同。',23,gray)
page('为什么要让模型能拟合曲线？','风速每增加 1 m/s，污染浓度的变化幅度并不固定','普通线性回归假设其他条件相同，风速每增加一个单位，模型就减去或加上固定的量。实际曲线会弯，尤其在高风速一端。我们用广义加性模型来拟合这条曲线。另外，相邻两天的误差有关联。考虑这种相关性后，一阶残差相关从零点四一降到零点零七。下面看这些方法在新一年里表现如何。',metrics+'03_regression_summary.json，gam_smooth_curves.WSPM')
let z=JSON.parse(fs.readFileSync('outputs/metrics/03_regression_summary.json')).gam_smooth_curves.WSPM,idx=z.x.map((_,j)=>j).filter(j=>j%8===0)
txt(70,202,670,44,'风速与模型估计的同日浓度（μg/m³）',23,gray,true)
s.charts.add('line',{position:{left:58,top:264,width:670,height:302},categories:idx.map(j=>z.x[j].toFixed(1)),series:[{name:'PM2.5',values:idx.map(j=>z.pred_pm25[j]),line:{fill:teal,width:5,style:'solid'}}],hasLegend:false,xAxis:{textStyle:{fontSize:16}},yAxis:{textStyle:{fontSize:18}}})
txt(312,574,300,48,'风速（m/s）',22,gray)
body(202,'普通线性回归','假定风速每增加一个单位，对数浓度就改变相同的量。')
body(408,'广义加性模型（GAM）','允许曲线转弯。高风速段的估计更不确定，还需要结合风向判断。')
txt(71,622,1146,65,'相邻日期的误差也有关联。加入一阶自相关校正后，站内残差相关系数由 0.411 降至 0.066。',23,gray)
page('同一天的天气能解释多少浓度变化？','用前三年建模，再用最后一年实测的天气估计当天浓度','我们让不同模型都做同一份试卷。看平均绝对误差，就是每次估计和实测差多少，取绝对值再平均。广义加性模型误差最小，但比线性回归只低一点一。这里用到了当天的真实天气，不能把这个成绩当作提前一天预报的效果。',metrics+'regression_model_comparison.csv')
table([['同日模型','决定系数 R²','平均绝对误差（μg/m³）'],['广义加性模型','0.6720','26.97'],['普通线性回归','0.6391','28.07'],['岭回归','0.6403','28.04'],['混合效应模型','0.6386','28.08'],['梯度提升树','0.6050','29.86'],['随机森林','0.5552','30.79']],[415,266,459],183,55)
txt(70,573,1150,52,'GAM 解释了测试集中约 67% 的浓度变异，平均误差比普通线性回归低 1.10 μg/m³。',23,teal,true)
txt(71,622,1146,65,'两折滚动验证中，GAM 的对数尺度 R² 也都高于普通线性回归和梯度提升树。',23,gray)
page('如果每年的天气都差不多呢？','比较 PM2.5 浓度的年均降幅，看看气象归一化如何改变趋势估计','假如某个冬天经常刮北风，即使排放没有减少，监测到的浓度也可能降低。我们把四年中出现过的天气作为共同的参照，让模型在相同的天气组合下重新估计每个时期的浓度。这样可以减少年际天气波动的干扰。看右边，调整以后，每年的下降幅度约为五点四。我们没有直接观测排放，所以不能把全部降幅都算成政策效果。',metrics+'meteorological_normalisation_monthly.csv，03_regression_summary.json')
big(76,210,'3.14 μg/m³','按实测月均值估计，天气较好的年份\n和天气较差的年份一起参与比较。')
big(681,210,'5.40 μg/m³','用 GAM 让各年经历同一组历史天气，\n再根据月均浓度计算长期变化。')
txt(73,428,1120,92,'调整后的年降幅为 5.40 μg/m³，95% 置信区间为 3.01 至 8.61 μg/m³。',26,navy,true)
txt(71,545,1146,65,'按 30 天分块重抽样，保留相邻日期的相关性。缺少排放清单，无法单独识别政策贡献。',23,gray)
page('最后一年的反弹，约 57% 与天气有关','2016 年 3 月至 2017 年 2 月，实测均值比上一年高 5.24 μg/m³','回到开头。我们保留正常的季节差异，只统一相同月份的天气。红色这部分是模型估计的天气影响，约三微克，占反弹的百分之五十七。还有零点九四是标准天气下的预测变化，一点三一是模型没能解释的部分。长期下降和某一年反弹可以同时发生。',metrics+'annual_weather_emission_decomposition.csv')
chart(['天气变化','标准天气下的变化','未解释部分'],[2.99,.94,1.31],'同比增加量的构成（μg/m³）','增加量')
big(784,224,'57%','天气项占实测增量的一半以上。\n2.99 ÷ 5.24 ≈ 57%',447)
txt(785,458,430,131,'另外两项也有贡献，不能把这次反弹全部归因于天气或排放。',25,gray)
txt(71,622,1146,65,'同月对比保留正常季节差异。标准天气下的变化和未解释部分合计为 2.25 μg/m³。',23,gray)
page('提前一天预报，平均会差多少？','第二年按季度滚动选模，第三年用预报误差校准区间，第四年独立测试','我们把问题换成明天会怎样。最简单的预测是照抄今天的读数，平均会差四十四点四。我们在训练期用四个季度轮流验证，选出了岭回归。它比照抄今天少差七点四，但和普通线性回归几乎打平。对重污染记录分组校准以后，预测区间也只覆盖了约一半的实测值。预报具体数字仍然不容易，所以接下来我们关注是否超过重污染线。',metrics+'forecast_comparison.csv、forecast_rolling_cv.csv')
chart(['沿用当天浓度','提升树','线性回归','岭回归'],[44.42,40.32,37.06,37.05],'次日平均绝对误差（μg/m³），越低越好','平均绝对误差')
body(214,'比照抄今天少差 7.37','岭回归的平均绝对误差为 37.05 μg/m³，较直接沿用当天浓度低约 17%。')
body(418,'与普通线性回归接近','两者的误差只差 0.01 μg/m³，不能据此认定岭回归有明显优势。')
txt(71,622,1146,65,'标称 80% 的预测区间覆盖了 78.43% 的实测值。重污染样本的覆盖率仅为 38.93%。',23,gray)
page('哪些站点明天更可能出现重污染？','4,251 条测试记录中，有 542 条次日浓度超过 150 μg/m³','我们可以把每个站点明天的风险排个序。随机拿一条重污染记录和一条普通记录，模型大约有百分之九十二的机会把重污染排在前面。这就是 AUC 的含义。两个模型的排序能力很接近，普通逻辑回归在平均精确率上还更好。进一步细分成四档，正确率只有五成左右。至于要不要发预警，还得考虑漏报的后果。',metrics+'binary_classification_comparison.csv、ordinal_classification_comparison.csv')
table([['重污染预警模型','排序能力 AUC','平均精确率 AP','Brier 分数'],['普通逻辑回归','0.9207','0.6305','0.0675'],['广义加性逻辑回归','0.9214','0.6011','0.0685'],['随机森林','0.9073','0.5879','0.0693']],[378,253,281,225],188,61)
txt(72,444,1135,58,'两种逻辑回归的 AUC 接近。普通逻辑回归的概率误差更小，Brier 分数更低。',28,teal,true)
txt(72,507,1118,84,'四档分类更难。使用相同的 16 项输入时，有序逻辑回归的准确率为 49.00%，多项逻辑回归为 52.18%，线性判别分析为 52.79%。',24,gray)
txt(71,622,1146,65,'7 天分块重抽得到两种逻辑回归 AUC 差的 95% 区间为 [−0.0066, 0.0097]，包含零。',23,gray)
page('明天有 30% 的重污染风险，要预警吗？','假设一次漏报的损失相当于五次误报。用一次误报作单位。','假设有一批情况相似的站点，明天超标的概率都是百分之三十。不预警的话，有三成概率会漏报，一次损失五份。预警的话，有七成概率会误报，一次损失一份。这样算，预警的平均损失更低。让两种损失相等，得到的临界概率是六分之一。这个代价比是我们用来讨论的假设。如果两种错误代价一样，门槛就回到百分之五十。',src+'4 章，成本比情景示例',true)
big(77,222,'1.50','不预警时，漏报的概率是 30%。\n平均损失为 30% × 5。')
big(682,222,'0.70','发出预警时，误报的概率是 70%。\n平均损失为 70% × 1。')
txt(75,436,1140,90,'预计损失较低的选择是预警。两种选择的分界点约为 16.7%。',30,white,true)
txt(71,545,1146,65,'设漏报与误报的代价比为 r。两种选择的预计损失相等时，预警门槛为 1 / (1 + r)。',23,light)
page('少漏报 197 次，同时多误报 373 次','同一批测试记录，使用同一个 GAM-Logit 模型，只改变触发预警的概率门槛','这张表是最直观的对照。真实的五百四十二次重污染中，原来能发现二百五十五次，现在发现四百五十二次。与此同时，误报从一百二十二次增加到了四百九十五次。按照刚才五比一的假设，把漏报数乘五再加上误报数，损失下降了百分之三十九。实际采用哪个门槛，要看能承受多少误报。',metrics+'cost_sensitive_thresholds.csv')
table([['预警门槛','正确预警','漏报','误报','加权损失'],['50%','255','287','122','1,557'],['16.7%','452','90','495','945']],[253,232,188,186,278],188,70)
txt(70,413,1150,67,'重污染召回率从 47.05% 提高到 83.39%',36,teal,true)
txt(72,491,1124,84,'按漏报一次算 5 份、误报一次算 1 份，加权损失下降 39.31%。代价是发出的预警中，超过一半属于误报。',25,gray)
txt(71,622,1146,65,'预警精确率从 67.64% 降至 47.73%。至少一站触发预警的天数从 57 天增至 112 天。',23,gray)
page('一次实际误报是怎样发生的？','系统回放　奥体中心站，2016 年 12 月 4 日预报次日浓度','这里切换到历史回放。十二月四日，奥体中心站测到了三百一十微克。按岭回归的预测分布，第二天超过一百五十的概率是百分之三十六点二。超过六分之一，系统就预警了。可第二天实际只有三十八点五。这次变化太快，模型没有跟上。现场操作时，先展示实测值，再把代价比调为一，看同一条记录的决定如何改变。',metrics+'scenario_replay.csv、video/demo.mp4，02:15')
s.images.add({blob:fs.readFileSync(join(work,'case.png')),contentType:'image/png',alt:'奥体中心站历史回放，系统显示预警与次日实测值',position:{left:65,top:179,width:496,height:488},fit:'contain'})
txt(608,211,607,99,'当天 310，次日实测仅 38.5',35,navy,true)
txt(610,323,582,136,'岭回归模型预测次日均值为 142.4 μg/m³。它估计超过 150 μg/m³ 的概率为 36.2%，高于 16.7% 的预警门槛。',26,gray)
txt(610,456,583,91,'系统发出了预警，但污染很快消散。\n模型高估了次日浓度。',28,teal,true)
txt(610,564,590,100,'把代价比调回 1，门槛升至 50%，同一站点的 36.2% 风险就不再触发预警。',23,gray)
page('小组分工与复核记录','第 15 组使用同一套站点和日期规则，将模型结果与实测记录逐条对照。','我们四人分别负责数据、回归、预警和原型。代码初稿、图表和材料制作都用到了生成式人工智能。举一个复核的例子，二月二十九日预测三月一日，应该按三月一日划分测试集。修正日期边界并剔除无效观测后，我们对同一批四千二百五十一条记录重新评分。', 'code/team.py、code/tests/test_pipeline.py，项目报告第 6、7 章')
table([['成员','分工','可复核的成果'],['彭奕尊','数据整理与统计诊断','12 站日表与目标日期切分'],['徐佳咏','回归与气象归一化','8 种同日模型与年度变化分解'],['刘梓涵','次日预测与预警','4 折选模与 10 档代价比较'],['唐独彪','原型与成果集成','5 个交互视图与 16 项自动化测试']],[200,365,572],192,68)
txt(72,535,1130,87,'我们用生成式 AI 辅助编写代码初稿、检查统计表述和制作演示材料。复核时发现了跨年样本归属和预警指标错配，修正后重新运行了测试。',24,gray)
txt(71,622,1146,65,'测试覆盖十档预警门槛、历史回放和自定义输入。项目仓库公开了逐条预测记录。',23,gray)
page('北京的空气质量在这四年里如何变化？','2013 年 3 月至 2017 年 2 月的监测结果','回到最初的问题。冬季更容易出现重污染，统一天气条件后，浓度仍呈下降趋势。最后一年确实反弹，其中约一半与天气有关。提前预警能让更多重污染得到关注，但误报也会增加。下一步我们希望接入次日天气预报，尤其是改善污染突然消散时的预测。谢谢老师。','项目报告第 7 章，https://github.com/pyz2190/beijing-air-quality-modeling',true)
;[['冬季','重污染站点日占比约为夏季的 4.7 倍。'],['长期趋势','统一天气条件后，PM2.5 每年下降约 5.40 μg/m³。'],['次日预警','在五倍漏报代价假设下，少漏报 197 次，多误报 373 次。']].forEach(([a,b],j)=>{txt(72,204+j*90,203,74,a,30,light,true);txt(280,204+j*90,930,74,b,29,white)})
txt(73,478,1140,74,'下一步将加入次日天气预报，检验模型能否更好地识别污染突变。',24,'#B9D6DF')
txt(74,543,1130,54,'按季节和预测水平分组后，重污染记录的区间覆盖率从 38.93% 升至 53.32%，仍有近一半落在区间外。',22,'#B9D6DF')
let url='https://github.com/pyz2190/beijing-air-quality-modeling'
txt(73,600,845,57,url,20,light).text.get('github.com/pyz2190/beijing-air-quality-modeling').link={uri:url}
txt(972,584,220,85,'谢谢老师',39,white,true)
fs.writeFileSync(join(work,'四人答辩讲稿.md'),script)
await(await PresentationFile.exportPptx(p)).save(join(work,'deck.pptx'))

