import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'serif','font.size':8})
def save(n): plt.tight_layout(); plt.savefig(n,dpi=300); plt.close()
# Fig: ablation
n=['Accept\nall','Verified\nchannel','Speed+\ndedup','Speed+dedup\n+anchor','Full\nengine']
p=[55,100,81.5,95.7,93.8]; f=[100,0,27.8,5.6,5.6]; r=[100,18.2,100,100,68.2]
plt.figure(figsize=(3.25,2.3)); x=range(5)
for o,v,l,c,h in [(-.27,p,'Precision','0.2',''),(0,r,'Recall','0.55','//'),(.27,f,'False positive rate','0.85','xx')]:
    plt.bar([i+o for i in x],v,.27,label=l,color=c,hatch=h,edgecolor='k',linewidth=.5)
plt.xticks(list(x),n,fontsize=6.5); plt.ylabel('Percent'); plt.ylim(0,135); plt.legend(fontsize=6,ncol=3,loc='upper center'); save('f1.png')
plt.figure(figsize=(3.25,2.0)); t=[50,60,70,80,85]
plt.plot(t,[1,1,1,1,0],'o-k',label='False positives'); plt.plot(t,[7,7,7,15,21],'s--',color='0.45',label='False negatives')
plt.xlabel('Actionable credibility threshold'); plt.ylabel('Number of tips'); plt.legend(); save('f2.png')
m=['Tip evaluation','Draft certificate','Isochrone','Text parsing','A* blueprint','MILP dispatch','Vision pipeline']
v=[.06,.18,.15,1.82,11.54,25.01,32.78]
plt.figure(figsize=(3.25,2.1)); plt.barh(m,v,color='0.4'); plt.xscale('log'); plt.xlabel('Mean latency (ms, log scale)'); save('f3.png')
