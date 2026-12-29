"""Spring, studio subject. Reproducible, metric, hand-animated on 30fps live-action track."""
import os,sys,json,time,math,random
from pathlib import Path
import numpy as np
import bpy
from mathutils import Vector, Matrix
import mathutils
if '--' not in sys.argv:raise ValueError('Pass a prepared shot folder and a mode after --')
A=sys.argv[sys.argv.index('--')+1:]
D=Path(A[0]).expanduser().resolve()
import hashlib
signature=hashlib.sha256((D/'capture.json').read_bytes()+Path(__file__).read_bytes()).hexdigest()
data=json.loads((D/'capture.json').read_text(encoding='utf-8'))
F=data['f']
MODEL_F=data['model_f']
scale0=float(data['scale'])
entry=data['show_frame']
beats=data.get('motion',list(range(283)))
assert 0<=entry<data['land'] and len(data['camera'])==len(data['twig'])==len(beats)==283

Cref=np.array(data['base'][:3]);Rref=np.array(data['base'][3:]).reshape(3,3)
def unproject(x,y,z):
 ray=Rref@np.array([(x-480)/MODEL_F,(270-y)/MODEL_F,-1.])
 return Cref+(z-Cref[2])/ray[2]*ray
def norm(a):
 return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-10)
def sat(x):return np.maximum(0,np.minimum(x,1))
def smooth(x):
 t=sat(x);return t*t*(3-2*t)
def step(a,b,x):return smooth((x-a)/(b-a))
def mix(a,b,t):return a+(b-a)*t
def pt(x,y,z,r):
 return np.r_[unproject(x,y,z),r]
def mat4(k):
 r=Matrix(np.array(k[3:]).reshape(3,3).tolist()).to_4x4();r.translation=Vector(k[:3]);return r
def assign(t,k,v):
 try:t.inputs[k].default_value=v
 except (KeyError,TypeError,ValueError):pass
def reset():
 bpy.ops.wm.read_factory_settings(use_empty=True)
 sc=bpy.context.scene
 sc.unit_settings.system='METRIC';sc.unit_settings.scale_length=0.10
 sc.render.fps=30;sc.frame_start=1;sc.frame_end=283;sc.world=bpy.data.worlds.new("Studio sky · diffuse office")
 sc.world.use_nodes=True
 bg=next(n for n in sc.world.node_tree.nodes if n.type=='BACKGROUND')
 bg.inputs['Color'].default_value=(.81,.86,.96,1)
 bg.inputs['Strength'].default_value=.235
 return sc
sc=reset()
def folder(label):
 c=bpy.data.collections.new(label);sc.collection.children.link(c);return c
woodcol=folder('01 · 褶皱、皮层和断面 / Old wood')
vegcol=folder('02 · 生长带 / Epiphytes')
stagecol=folder('03 · 实拍机位与柔光 / Plate match')
root=bpy.data.objects.new('枝条 · 手指随动与落纸',None);woodcol.objects.link(root)
root.empty_display_size=.07
def shad(name,kind='bark',color=None):
 m=bpy.data.materials.new(name);m.use_nodes=True;tree=m.node_tree;N=tree.nodes;L=tree.links
 p=N.get('Principled BSDF');p.location=(540,55);N['Material Output'].location=(1120,40)
 def node(typ,x,y):
  n=N.new('ShaderNode'+typ);n.location=(x,y);return n
 def link(a,aa,b,bb):L.new(a.outputs[aa],b.inputs[bb])
 def mult(inp,j,x,y,op='MULTIPLY'):
  n=node('Math',x,y);n.operation=op;n.inputs[1].default_value=j;link(inp,0,n,0);return n
 if color is not None:
  assign(p,'Base Color',(*color,1));assign(p,'Roughness',.77);assign(p,'Specular IOR Level',.22)
  return m
 att=node('Attribute',-1100,200);att.attribute_name='tint'
 coords=node('TexCoord',-1280,-260)
 def noise(src,idx,scale,detail,x,y,rough=.63,dist=.15):
  no=node('TexNoise',x,y);link(src,idx,no,'Vector');assign(no,'Scale',scale);assign(no,'Detail',detail);assign(no,'Roughness',rough);assign(no,'Distortion',dist);return no
 def mulColor(a,k,b,q,fac,x,y):
  n=node('MixRGB',x,y);n.blend_type='MULTIPLY';n.inputs[0].default_value=fac;link(a,k,n,1);link(b,q,n,2);return n
 def ramp(no,coords,x,y):
  n=node('ValToRGB',x,y);r=n.color_ramp; r.elements.remove(r.elements[1])
  for idx,(loc,co) in enumerate(coords):
   b=r.elements.new(loc) if idx else r.elements[0];b.position=loc;b.color=(*co,1.)
  link(no,'Fac',n,0);return n
 if kind=='bark':
  axes=node('Attribute',-1275,-715);axes.attribute_name='fibers'
  plate=noise(axes,'Vector',1.7,5.1,-1000,-720,.62,.37)
  cellular=node('TexVoronoi',-720,-675);cellular.feature='DISTANCE_TO_EDGE';assign(cellular,'Scale',2.7);assign(cellular,'Randomness',.91)
  warp=node('VectorMath',-820,-990);warp.operation='SCALE';assign(warp,'Scale',.38);link(plate,'Color',warp,0)
  add=node('VectorMath',-600,-958);add.operation='ADD';link(axes,'Vector',add,0);link(warp,0,add,1);link(add,0,cellular,'Vector')
  cr=node('ValToRGB',-410,-705);link(cellular,'Distance',cr,'Fac')
  for i,(loc,t) in enumerate([(.0,.29),(.065,1.)]):
   cr.color_ramp.elements[i].position=loc;cr.color_ramp.elements[i].color=(t,t,t,1.)
  grain=noise(coords,'Object',125,5.0,-999,-192,.66,.32)
  mottles=noise(coords,'Object',20,6.3,-978,33,.79,.61)
  grey=ramp(mottles,[(.25,(.14,.105,.092)),(.43,(.36,.32,.307)),(.50,(.77,.743,.722)),(.614,(1.18,1.16,1.13)),(.71,(1.64,1.74,1.64))],-695,140)
  surface=mulColor(att,'Color',grey,0,.96,-350,190)
  v=mulColor(surface,0,cr,0,.60,-105,197)
  sp=ramp(grain,[(.24,(.18,.15,.1)),(.455,(.66,.63,.64)),(.60,(1.18,1.17,1.12)),(.779,(1.93,1.76,1.53))],-690,-166)
  s=mulColor(v,0,sp,0,.94,142,170);link(s,0,p,'Base Color')
  b=node('Bump',13,-356);link(cr,0,b,'Height');assign(b,'Distance',.0037);assign(b,'Strength',.47)
  b2=node('Bump',268,-179);link(b,'Normal',b2,'Normal');link(grain,'Fac',b2,'Height');assign(b2,'Strength',.48);assign(b2,'Distance',.0033);link(b2,'Normal',p,'Normal')
  assign(p,'Roughness',.73);assign(p,'Specular IOR Level',.29)
 elif kind in ('leaf','fern','moss'):
  rest=node('Attribute',-1080,-317);rest.attribute_name='fibers'
  coarse=noise(rest,'Vector',68,3.4,-770,10,.64,.1)
  grey=ramp(coarse,[(.22,(.38,.49,.38)),(.47,(.88,.96,.72)),(.73,(1.45,1.18,.97))],-518,9)
  var=mulColor(att,'Color',grey,0,.70,-235,202);link(var,0,p,'Base Color')
  assign(p,'Roughness',.49 if kind!='moss' else .86);assign(p,'Specular IOR Level',.31 if kind!='moss' else .22)
  if kind!='moss':
   micro=noise(rest,'Vector',247,2.6,-632,-356,.55,.1)
   b2=node('Bump',198,-195);link(micro,'Fac',b2,'Height');assign(b2,'Strength',.23);assign(b2,'Distance',.00053);link(b2,'Normal',p,'Normal')
   # Each lamina receives stable petiole-to-tip and edge coordinates.
   # The two banks of diagonal veins meet at the raised midrib.
   uv=node('Attribute',-1520,830);uv.attribute_name='blade'
   sp=node('SeparateXYZ',-1320,845);link(uv,'Vector',sp,0)
   def op(what,x,y,port1,k1,port2=None,k2=0,v=None):
    val=node('Math',x,y);val.operation=what;link(port1,k1,val,0)
    if port2 is not None:link(port2,k2,val,1)
    if v is not None:val.inputs[1].default_value=v
    return val
   outer=op('ABSOLUTE',-1100,710,sp,1)
   band=op('MULTIPLY',-1100,1010,sp,0,v=6.5)
   branch=op('MULTIPLY',-924,718,outer,0,v=1.02)
   u=op('SUBTRACT',-742,971,band,0,branch,0)
   vein=op('PINGPONG',-552,898,u,0,v=.50)
   ridges=op('SUBTRACT',-365,799,vein,0,v=.075)
   fine=op('MULTIPLY',-199,780,ridges,0,v=-10.5);fine.use_clamp=True
   rib=op('SUBTRACT',-518,609,outer,0,v=.069)
   spine=op('MULTIPLY',-312,593,rib,0,v=-11.0);spine.use_clamp=True
   minor=op('MULTIPLY',-81,740,fine,0,v=.19)
   mask=op('ADD',91,620,minor,0,spine,0)
   contrast=op('MULTIPLY',195,550,mask,0,v=.49);contrast.use_clamp=True
   lighten=node('MixRGB',363,447);lighten.blend_type='MIX'
   link(contrast,0,lighten,0);link(var,0,lighten,1)
   lighten.inputs[2].default_value=(.31,.35,.115,1.)
   link(lighten,0,p,'Base Color')
   b3=node('Bump',377,-434);link(mask,0,b3,'Height');assign(b3,'Strength',.31);assign(b3,'Distance',.00024);link(b2,'Normal',b3,'Normal');link(b3,'Normal',p,'Normal')
   tr=node('BsdfTranslucent',490,323);link(lighten,0,tr,0)
   comb=node('MixShader',885,104);comb.inputs[0].default_value=.294 if kind=='leaf' else .265
   link(p,0,comb,1);link(tr,0,comb,2);link(comb,0,N['Material Output'],0)
 else:
  grain=noise(coords,'Object',196,3.7,-666,50,.75,.39)
  gray=ramp(grain,[(.23,(.18,.155,.12)),(.44,(.73,.65,.58)),(.64,(1.14,1.05,.94)),(.77,(1.5,1.45,1.28))],-406,25)
  s=mulColor(att,'Color',gray,0,.9,85,185);link(s,0,p,'Base Color')
  b=node('Bump',162,-240);link(grain,'Fac',b,'Height');assign(b,'Distance',.0038);assign(b,'Strength',.48);link(b,'Normal',p,'Normal')
  assign(p,'Roughness',.85);assign(p,'Specular IOR Level',.19)
 return m
def mesh(name,vs,fs,mat,col=woodcol,colors=None,fibers=None,parent=True,smoothshade=True):
 vs=np.ascontiguousarray(vs,dtype=np.float32).reshape(-1,3)
 fs=np.ascontiguousarray(fs,dtype=np.int32)
 m=bpy.data.meshes.new(name);m.vertices.add(len(vs));m.vertices.foreach_set('co',vs.ravel())
 m.loops.add(fs.size);m.loops.foreach_set('vertex_index',fs.ravel())
 m.polygons.add(len(fs));m.polygons.foreach_set('loop_start',np.arange(0,fs.size,fs.shape[1],dtype=np.int32));m.update(calc_edges=True)
 if smoothshade:m.polygons.foreach_set('use_smooth',np.ones(len(fs),bool))
 if colors is not None:
  a=m.color_attributes.new(name='tint',type='FLOAT_COLOR',domain='POINT');clr=np.empty((len(vs),4),np.float32);clr[:,:3]=np.asarray(colors).reshape(-1,3);clr[:,3]=1.;a.data.foreach_set('color',clr.ravel())
 if fibers is not None:
  att=m.attributes.new('fibers','FLOAT_VECTOR','POINT');att.data.foreach_set('vector',np.ascontiguousarray(fibers,np.float32).ravel())
 o=bpy.data.objects.new(name,m);col.objects.link(o)
 if mat is not None:m.materials.append(mat)
 if parent:o.parent=root
 return o
def tube_faces(n,m,batch=1):
 a=np.arange((n-1)*m).reshape(-1,m);b=np.roll(a,-1,axis=1)
 faces=np.stack([a,b,b+m,a+m],axis=-1).reshape(-1,4)
 return (faces[None,:,:]+np.arange(batch)[:,None,None]*(n*m)).reshape(-1,4)
def spline(X,n):
 X=np.array(X);dist=np.linalg.norm(np.diff(X[:,:3],axis=0),axis=1)
 s=np.r_[0,np.cumsum(dist)];s=s/s[-1]
 grad=np.gradient(X,s,axis=0);grad[1:-1]*=.83
 q=np.linspace(0,1,n);id=np.clip(np.searchsorted(s,q,side='right')-1,0,len(s)-2)
 h=(s[id+1]-s[id])[:,None];t=(q[:,None]-s[id,None])/h
 return (1-3*t*t+2*t**3)*X[id]+(3*t*t-2*t**3)*X[id+1]+t*(1-t)**2*grad[id]*h-t*t*(1-t)*grad[id+1]*h
def basis(line):
 t=norm(np.gradient(line,axis=0));aux=np.array([0.,0.,1.])
 if np.max(abs(t@aux))>.93:aux=np.array([0.,1.,0.])
 l=norm(np.cross(aux,t));u=np.cross(t,l);return t,l,u
def cell_noise(rng,s,a,ns,na):
 vals=rng.uniform(-1,1,(ns+2,na))
 us=s*ns;ua=a*na
 v=np.floor(us).astype(int);u=np.floor(ua).astype(int)
 b=smooth(us-v);c=smooth(ua-u)
 return mix(mix(vals[v,u%na],vals[v,(u+1)%na],c),mix(vals[v+1,u%na],vals[v+1,(u+1)%na],c),b)

# Actual 3D shell and sculpted fibres
barkmat=shad('灰褐皮层 · 纵裂与地衣','bark')
ringmat=shad('层叠的木质纤维','cut')
stemmat=shad('芽柄和细茎','moss')
leafmat=shad('薄叶 · 正反面透光','leaf')
fernmat=shad('孢子叶 · 细透射','fern')
mossmat=shad('苔藓 · 顶部焦黄','moss')
MAIN=[(314,348,.029,.029),(320,349,.030,.031),(327,348,.032,.033),(340,346,.033,.030),(355,339,.039,.033),(368,336,.043,.034),(378,334,.048,.040),(390,332,.051,.033),(405,329,.053,.027),(417,324,.064,.027),(424,321,.069,.027),(436,317,.075,.032),(446,315,.081,.028),(456,310,.097,.025),(465,298,.108,.024),(469,294,.110,.028),(479,295,.119,.025),(496,286,.129,.025),(513,281,.143,.020),(523,274,.155,.020),(528,262,.165,.023),(538,247,.191,.019),(540,240,.198,.019),(551,235,.203,.018),(559,227,.203,.024),(571,227,.21,.019),(581,221,.214,.018),(601,221,.201,.016),(607,222,.191,.021),(624,231,.159,.015),(635,232,.148,.015),(646,240,.128,.017),(662,236,.109,.013),(678,240,.087,.016),(691,246,.063,.013),(709,249,.036,.012),(727,255,.0092,.009),(752,256,.0085,.0052),(774,260,.0075,.0018)]
SIDE=[
 [(353,340,.039,.015),(343,334,.055,.011),(337,326,.086,.0085),(335,322,.098,.007)],
 [(431,321,.070,.014),(438,308,.094,.011),(437,304,.106,.009),(440,301,.112,.0061)],
 [(436,302,.138,.005),(441,302,.109,.004),(443,300,.111,.0028)],
 [(467,294,.101,.012),(460,290,.138,.008),(458,283,.15,.006),(452,279,.159,.0046)],
 [(497,285,.129,.017),(506,287,.125,.013),(508,293,.119,.012),(511,297,.101,.009),(511,302,.095,.006),(514,304,.091,.005)],
 [(538,242,.211,.007),(535,235,.244,.005),(533,232,.252,.0042)],
 [(601,220,.202,.010),(606,228,.178,.0092),(617,243,.148,.008),(624,251,.137,.006),(639,251,.143,.0044)],
 [(622,250,.141,.0036),(625,255,.125,.0026),(628,257,.122,.0017)],
 [(646,240,.128,.009),(650,237,.142,.006),(650,235,.149,.005),(652,234,.154,.004)],
 [(678,240,.087,.011),(678,224,.126,.010),(681,218,.14,.008),(677,208,.165,.006),(678,202,.181,.004),(674,190,.202,.0026),(675,186,.217,.0013)],
 [(677,209,.165,.005),(683,203,.169,.0038),(687,200,.174,.0018)],
 [(709,249,.036,.009),(713,256,.021,.007),(718,260,.011,.007),(720,265,.005,.0043)],
 [(737,255,.008,.0045),(739,250,.022,.004),(737,247,.029,.0028)],
 [(394,332,.050,.015),(393,325,.077,.011),(399,320,.097,.0065)],
 [(556,225,.233,.009),(561,228,.240,.006),(567,228,.245,.004)]]
def make_twig(coords,idx,main=False,custom=False):
 rng=np.random.default_rng(93013+idx*17)
 ctrl=np.array(coords) if custom else np.array([pt(*p) for p in coords])
 n,m=(926,112) if main else (max(60,31*len(ctrl)),36)
 track=spline(ctrl,n);center=track[:,:3];rad=np.maximum(.0008,track[:,3:4])
 t,l,u=basis(center)
 s=np.linspace(0,1,n)[:,None];a=np.arange(m)[None,:]/m
 f0=cell_noise(rng,s,a,8 if main else 4,7);f1=cell_noise(rng,s,a,35 if main else 9,14)
 b=a+.035*f0+.016*f1+.012*np.sin(s*62+a*5.1*np.pi)
 ridges=cell_noise(rng,s,b,33 if main else 9,23 if main else 13)
 hollows=cell_noise(rng,s,b,96 if main else 19,49 if main else 19)
 crack=np.power(np.clip((.225-np.abs(ridges))/.225,0,1),2)
 dry=cell_noise(rng,s,a,124 if main else 22,27)
 pits=cell_noise(rng,s,a,311 if main else 35,42)
 rings=2*np.pi*a
 surf=rad*(1+.074*f0+.038*f1+.073*ridges+.043*hollows-.083*crack+.020*dry+.018*pits)
 dirs=l[:,None]*np.cos(rings)[:,:,None]+u[:,None]*np.sin(rings)[:,:,None]
 edge_disp=(.0018*pits+.0024*hollows+.006*f0+.005*dry)*(np.exp(-s*144)+np.exp(-(1-s)*136)) if main else rad*(pits*.09+dry*.1)*(np.exp(-s*55)+np.exp(-(1-s)*55))
 vs=center[:,None]+dirs*surf[:,:,None]+edge_disp[:,:,None]*t[:,None]
 if main:vs[:,:,2]=np.maximum(-.001,vs[:,:,2])
 tint=(1.+.24*f0+.24*f1+.18*ridges+.18*hollows+.15*dry+.13*pits-.57*crack)[:,:,None]*np.array([.234,.188,.153])
 al=smooth((dry+.22*f1-.26)/.61)[:,:,None]
 tint=tint*(1-al*.41)+np.array([.153,.15,.143])*al
 # Irregular grey-blue crustose lichen and the warmer wood exposed by peeling.
 chalk=cell_noise(rng,s,a,31 if main else 12,11)
 ivory=smooth((.77*chalk+.33*dry+.23*hollows-.55)/.21)[:,:,None]
 tint=mix(tint,np.array([.53,.513,.43])*(.8+.21*dry[:,:,None]),ivory*.88)
 flay=smooth((-.79*chalk-.41*ridges+.24*dry-.54)/.25)[:,:,None]
 tint=mix(tint,np.array([.357,.217,.111])*(.89+.16*dry[:,:,None]),flay*.69)
 fiber=np.stack([s.repeat(m,axis=1)*np.linalg.norm(np.diff(center,axis=0),axis=1).sum()*6,np.cos(2*np.pi*b)*rad*46,np.sin(2*np.pi*b)*rad*46],axis=-1)
 mesh(('枯枝主干' if main else '干枯细枝')+' %02d'%idx,vs,tube_faces(n,m),barkmat,colors=tint,fibers=fiber)
 for end in [0,-1]:
  edge=vs[end];r=rad[end,0]
  loops=54 if main and end==0 else 7
  fracs=np.linspace(1.,.001,loops)[:,None];base=center[end];dn=t[end]*(1 if end==-1 else -1)
  cap=base[None,None]+fracs[:,:,None]*(edge[None]-base[None,None])
  rgn=fracs+(np.sin(5*rings)*.022+np.sin(9*rings)*.009+np.cos(2*rings)*.025)*fracs
  ringtone=(.89+.20*np.sin(49*rgn)+.09*np.cos(93*rgn)+rng.uniform(-.15,.15,rgn.shape))
  cap=cap+dn*(r*(.042*ringtone-.08)+rng.uniform(-.00019,.00019,rgn.shape))[:,:,None]
  cap[0]=edge
  clr=ringtone[:,:,None]*np.array([.415,.285,.162])
  clr[fracs[:,0]>.79]*=.51
  for a0 in (.36,.78,.952,.05):
   cr=(np.abs(a+.01*np.sin(fracs*12)-a0)<.009)&(fracs>rng.uniform(.42,.79))
   clr[cr]*=.17
  polys=tube_faces(loops,m)
  if end==0:polys=polys[:,::-1]
  mesh('断面 %02d.%d'%(idx,end),cap,polys,ringmat,colors=clr)
 return center,t,l,u,rad[:,0],vs
line,tan,side,up,radius,shell=make_twig(MAIN,0,True)
for i,coord in enumerate(SIDE):
 anchor=pt(*coord[0])
 if i==2:other=trees[1][0]
 elif i==7:other=trees[6][0]
 elif i==10:other=trees[9][0]
 else:other=line
 if i==0:trees=[]
 idx=int(np.argmin(np.linalg.norm(other-anchor[:3],axis=1)))
 arr=np.array([pt(*p) for p in coord]);arr[0,:3]=other[idx];trees.append(make_twig(arr,i+1,custom=True))
pivot=unproject(375,335,.048)
# Paired spurs at the thumb, both part of the same rigid fork.
for j,xyz in enumerate([[[.011,-.043,.019],[.005,-.097,.050],[-.012,-.113,.060]],[[-.039,.028,-.016],[-.068,.07,-.031],[-.071,.103,-.038]]]):
 ctrl=np.vstack([np.r_[pivot,.027],np.c_[pivot+np.array(xyz),[.022,.015,.0095]]])
 make_twig(ctrl,17+j,custom=True)
def bark_plates():
 rng=np.random.default_rng(914)
 # Chipped bark shells and curled slivers aligned to the actual trunk.
 N=1140;m=7;d=4
 i=rng.integers(0,len(line)-36,N)
 j=rng.integers(0,112,N)
 length=rng.integers(5,32,N)
 width=rng.uniform(.86,6.75,N)
 v=np.linspace(0,1,m)[None,:,None];w=np.linspace(-1,1,d)[None,None,:]
 a=np.round(i[:,None,None]+length[:,None,None]*v+w*rng.uniform(-1.,1.,(N,1,1))).astype(int)
 q=np.round(j[:,None,None]+w*width[:,None,None]*.5*(.59+.42*np.sin(v*np.pi))+v*rng.uniform(-2.7,2.7,(N,1,1))).astype(int)
 a=np.clip(a,0,len(line)-1);q%=112
 p=shell[a,q];r=radius[a]
 p=p+norm(p-line[a])*r[:,:,:,None]*(v**2*rng.uniform(.018,.16,(N,1,1))-.01-.03*w**2)[:,:,:,None]
 z=rng.uniform(.55,1.43,(N,1,1))*(1.-w*.21)*(.83+.24*v)
 colors=z[:,:,:,None]*np.array([.224,.188,.156])
 faces=grid(N,m,d)
 mesh('脱落中的树皮 · 1140 枚',p,faces,barkmat,colors=colors,fibers=p*[9,72,96],smoothshade=False)
def grid(count,rows,cols):
 i=(np.arange(rows-1)[:,None]*cols+np.arange(cols-1)[None,:]).ravel()
 polys=np.stack([i,i+1,i+1+cols,i+cols],axis=1)
 return (polys[None]+np.arange(count)[:,None,None]*(rows*cols)).reshape(-1,4)
bark_plates()

def mkplane(name,size,height,mat):
 o=mesh(name,[[-size,-size,height],[size,-size,height],[size,size,height],[-size,size,height]],[[0,1,2,3]],mat,stagecol,parent=False)
 return o
paper=mkplane('纸面与白桌 · 只承接阴影',12,0,shad('无涂布纸',color=(.84,.798,.756)))
paper.is_shadow_catcher=True
def area(label,xyz,w,h,watts,rgb,look=(.03,-.27,.04)):
 lamp=bpy.data.lights.new(label,'AREA');lamp.energy=watts;lamp.shape='RECTANGLE';lamp.size=w;lamp.size_y=h;lamp.color=rgb
 o=bpy.data.objects.new(label,lamp);stagecol.objects.link(o);o.location=xyz
 o.rotation_euler=(Vector(look)-Vector(xyz)).to_track_quat('-Z','Y').to_euler()
 return o
key=area('右上方漫射窗光',(2.29,1.11,5.98),3.89,2.79,175,(1.,.964,.917))
fill=area('柔光 · 正面填充',(-2.15,-3.0,3.92),3.8,4.5,21,(.94,.97,1.0))
strip=area('天花板条形反射',(-2.35,1.76,4.65),1.17,.62,14,(1.,.987,.96))
bounce=area('纸面上方的冷色天光',(-.5,1.9,2.41),1.72,.74,5.7,(.86,.943,1.))
cam=bpy.data.objects.new('实拍镜头 · 跟踪',bpy.data.cameras.new('Matched camera'));stagecol.objects.link(cam);sc.camera=cam
cam.data.type='PERSP';cam.data.lens=36*F/960;cam.data.sensor_width=36;cam.data.sensor_fit='HORIZONTAL';cam.data.clip_start=.05;cam.data.clip_end=90
cam.data.dof.use_dof=False
def position(frame):
 cam.matrix_world=mat4(data['camera'][frame])
 root.matrix_world=mat4(data['twig'][frame]) @ Matrix.Scale(scale0,4)
 root.hide_render=frame<entry
def stage_render():
 r=sc.render;r.resolution_x=3840;r.resolution_y=2160;r.resolution_percentage=100
 r.engine='CYCLES';r.film_transparent=True;r.use_compositing=False;r.use_sequencer=False
 if hasattr(r.image_settings,'media_type'):
  r.image_settings.media_type='IMAGE'
 r.image_settings.file_format='OPEN_EXR';r.image_settings.color_mode='RGBA';r.image_settings.color_depth='16';r.image_settings.exr_codec='ZIP'
 cy=sc.cycles;cy.device='GPU';cy.samples=128;cy.use_denoising=True;cy.use_adaptive_sampling=True;cy.adaptive_threshold=.015;cy.adaptive_min_samples=12
 cy.max_bounces=6;cy.diffuse_bounces=3;cy.glossy_bounces=3;cy.transmission_bounces=4;cy.transparent_max_bounces=8;cy.caustics_reflective=False;cy.caustics_refractive=False;cy.sample_clamp_indirect=4.
 r.use_persistent_data=True;sc.view_settings.view_transform='Standard'
 sc.render.use_motion_blur=False
 sc.render.use_border=True;sc.render.use_crop_to_border=True
 sc.render.image_settings.compression=18
def crop(frame,thin=False):
 # Arbitrary new cameras can put penumbrae anywhere on the desk.
 return [0,0,960,540]
def set_crop(box):
 x0,y0,x1,y1=box
 r=sc.render
 # Keep normalized borders safely within their target pixel at all working percentages.
 r.border_min_x=(x0+.006)/960;r.border_min_y=(540-y1+.006)/540
 r.border_max_x=min(1.,(x1+.006)/960);r.border_max_y=min(1.,(540-y0+.006)/540)
def hardware():
 if os.getenv('SPRING_DEVICE')=='CPU':
  sc.cycles.device='CPU'
  sc['runtime_gpu']='CPU'
  return 'CPU'
 p=bpy.context.preferences.addons['cycles'].preferences
 for mode in ('OPTIX','CUDA'):
  try:
   p.compute_device_type=mode;p.refresh_devices()
   active=[]
   for d in p.devices:
    d.use=d.type==mode and d.type!='CPU'
    if d.use:active.append(d.name)
   if active:
    print('ACTIVE_DEVICE',mode,active,flush=True);sc['runtime_gpu']=','.join(active);return mode
  except Exception as ex: print(type(ex).__name__,str(ex)[:140],flush=True)
 raise RuntimeError('No OptiX or CUDA device found. Configure a supported renderer or request a CPU job explicitly.')
stage_render()

# Each colony has persistent, individually seeded roots. The mantle wraps the
# bark and rolls away from the hand. Buds reach first, then stems and fronds.
Z=np.array([0.,0.,1.])
Y=np.array([0.,1.,0.])
X=np.array([1.,0.,0.])
tau=2*np.pi
def sample(A,u):
 idx=sat(u)*(len(A)-1.0001)
 a=idx.astype(int);b=idx-a
 return A[a]+(A[a+1]-A[a])*(b if A.ndim==1 else b[:,None])
def blur1(A,num):
 k=np.exp(-.5*(np.arange(-num*3,num*3+1)/num)**2);k/=k.sum()
 return np.stack([np.convolve(np.pad(x,(num*3,num*3),'edge'),k,'valid') for x in A.T],axis=-1)
Tr=norm(blur1(tan,19))
Sr=norm(np.cross(Z,Tr))
Ur=np.cross(Tr,Sr)
def curve(seq,f):
 k=np.array(seq,dtype=float)
 idx=np.clip(np.searchsorted(k[:,0],f)-1,0,len(k)-2)
 a=k[idx];b=k[idx+1];t=step(a[...,0],b[...,0],f)
 return mix(a[...,1],b[...,1],t)
# A single excursion across the real bend. Tangents are continuous even where
# it hesitates, and clamp to zero when changing direction.
MOVE=[(48,.142),(66,.146),(77,.177),(84,.198),(88,.196),(94,.229),(104,.338),(115,.448),(122,.472),(130,.437),(136,.466),(150,.615),(165,.744),(174,.780),(182,.776),(188,.762),(196,.713),(209,.571),(225,.367),(236,.264),(245,.225),(253,.234),(266,.232),(282,.232)]
REACH=[(50,0),(57,.083),(64,.365),(72,.747),(81,.933),(86,.951),(92,.838),(102,1.032),(114,1.095),(122,1.056),(130,.966),(143,1.128),(153,1.129),(168,1.031),(177,.969),(187,.947),(199,1.041),(215,1.111),(231,1.054),(242,1.083),(250,1.105),(266,1.086)]
HEIGHT=[(51,0),(61,.272),(69,.675),(77,.913),(85,1.022),(92,.831),(103,.991),(118,1.063),(124,1.021),(132,1.104),(146,1.122),(156,1.041),(169,1.103),(179,1.138),(187,1.043),(202,1.095),(221,1.10),(239,1.193),(248,1.19),(258,1.126),(272,1.16)]
ROLL=[(51,-.48),(79,.034),(86,.177),(94,-.185),(108,-.698),(118,-.481),(130,.264),(149,-.173),(161,-.25),(177,.32),(190,-.136),(207,-.203),(222,.136),(235,.174),(249,-.028),(264,.054),(278,.035)]
def crawl(t):
 p=np.asarray(MOVE,dtype=np.float64);x=p[:,0];y=p[:,1];h=np.diff(x);r=np.diff(y)/h
 tang=np.zeros_like(x)
 for i in range(1,len(x)-1):
  if r[i-1]*r[i]>0:
   a=2*h[i]+h[i-1];b=h[i]+2*h[i-1]
   tang[i]=(a+b)/(a/r[i-1]+b/r[i])
 j=np.clip(np.searchsorted(x,t)-1,0,len(h)-1);u=sat((t-x[j])/h[j])
 return y[j]+(y[j+1]-y[j])*u*u*(3.-2.*u)+h[j]*u*(1-u)*((1-u)*tang[j]-u*tang[j+1])
def axis_at(f,ss,phase,second=False,stiff=0.):
 noise=phase*.31+ss*1.8
 if second:
  onset=190+5*phase-ss*4
  t=f-.4*phase
  pos=curve([(181,.789),(196,.774),(207,.815),(222,.771),(233,.787),(241,.788),(248,.788),(263,.786)],t)
  scale=curve([(178,.055),(191,.067),(199,.155),(210,.262),(215,.225),(229,.405),(237,.502),(246,.594),(252,.571),(266,.56)],t)
  breath=curve([(180,.115),(192,.235),(202,.387),(211,.52),(216,.37),(228,.65),(237,.732),(247,.954),(255,.851),(266,.912)],t)
  roll=curve([(181,-.69),(208,-.51),(216,.22),(227,-.27),(246,.144),(256,-.135),(272,-.03)],t)
  grow=step(180+phase*3+abs(ss)*5,202+phase*2+ss*3,f)
  sway=(.36*np.sin(.53*(t-237)+noise)*np.exp(-np.maximum(0,t-243)*.11))*(.06+.94*step(218,243,t))
 else:
  # Different bands take the load in sequence. The forward end finds
  # purchase before the back catches up, with almost no jitter at rest.
  direction=1.-2.*step(175,186,f)
  activity=step(84,99,f)*(1.-.81*step(110,118,f)*(1.-step(131,144,f)))*(1.-step(236,250,f))
  cycle=2*np.pi*(f-90)/19.-direction*ss*2.8
  t=f-.21*phase-stiff*(1.96+.55*phase)+activity*(direction*ss*2.08+1.06*np.sin(cycle+.21*phase))
  pos=crawl(t);scale=curve(REACH,t);breath=curve(HEIGHT,t);roll=curve(ROLL,t)
  grow=step(49.0+phase*1.5+abs(ss)*15,72+phase*2+abs(ss)*11,t)
  sway=np.sin((t+noise)*.327)*(.045+.052*step(82,108,t))*(1.-step(231,268,t))
 pos2=pos if second else crawl(t-1.)
 velo=np.clip((pos-pos2)*37,-.67,.67)
 # Body compression is greatest at a reversal, not midway through a run.
 c=pos+ss*(.213 if second else .239)*scale
 c=np.where(c<.012,.012+.006*np.tanh((c-.012)/.027),np.where(c>.978,.978+.016*np.tanh((c-.978)/.023),c))
 volume=breath*grow*(1+.018*np.sin(noise*1.91+t*.227)*(1-step(240,269,t)))
 return c,volume,roll,velo,sway
def orient(dir):
 # Tangent field with no threshold flips near upright stems.
 x,y,z=dir[...,0],dir[...,1],dir[...,2]
 d=np.maximum(1.+z,1e-6)
 v=norm(np.stack([1-x*x/d,-x*y/d,-x],axis=-1))
 return v,np.cross(dir,v)
def skins(path,rad,N=5,delta=0):
 dd=norm(np.gradient(path,axis=1));v1,v2=orient(dd[:,0])
 v2=norm(np.cross(dd,v1[:,None]))
 v1=norm(np.cross(v2,dd))
 angle=np.arange(N)*(tau/N)+delta
 return path[:,:,None]+(np.cos(angle)[None,None,:,None]*v1[:,:,None]+np.sin(angle)[None,None,:,None]*v2[:,:,None])*rad[:,:,None,None]
def clamp_floor(p):
 z=p[...,2]
 p[...,2]=np.where(z<.025,.0013+.0237*np.exp(np.minimum(0,(z-.025)/.0237)),z)
 return p
active_plants={}
showing=set()
def geo(label,vs,faces,mat,colors,sm=True):
 if label not in active_plants:
  obj=mesh(label,vs,faces(),mat,vegcol,colors=colors(),fibers=vs,smoothshade=sm)
  active_plants[label]=obj
 else:
  obj=active_plants[label]
  obj.data.vertices.foreach_set('co',np.ascontiguousarray(vs,dtype=np.float32).ravel())
  obj.data.update()
 obj.hide_render=False;obj.hide_viewport=False;showing.add(label)
def place(f,n,seed,second=False,typ=0,stiff=.0):
 rng=np.random.default_rng(seed+int(second)*6107)
 rnd=lambda a,b:rng.uniform(a,b,n)
 # clumps sharing coloration and habit, more space between crowns
 groups=(28 if second else 56)
 group=rng.integers(0,groups,n)
 core=rng.uniform(-.993,.993,groups)
 spread=.043 if not second else .057
 ss=np.clip(core[group]+rng.normal(0,spread,n),-1,1)
 phase=rnd(-1,1)
 ang0=rng.uniform(-2.95,2.96,groups)
 angle=ang0[group]+rng.normal(0,.24,n)
 if typ==0:
  ss=rnd(-1,1);angle=rnd(-np.pi,np.pi)
 elif typ==1:
  angle*=.85
 elif typ==2:
  ss=rnd(-.97,.99);angle=rnd(-1.66,1.63)
 elif typ==3:
  ss=rnd(-.95,.952);angle=rnd(-1.16,1.22)
  # Known individual fronds at opposite ends, plus wild unpaired fronds.
  ss[:5]=[-.91,-.534,-.22,.54,.9];angle[:5]=[-.27,.18,-.38,-.68,.14]
 elif typ==4:
  ss=rnd(-.99,.989);angle=rnd(-2.73,2.78)
 elif typ==5:
  ss=rnd(-.97,.97);angle=rnd(-1.01,1.4)
 q,vol,roll,velo,sway=axis_at(f,ss,phase,second,stiff)
 P=sample(line,q);T=norm(sample(Tr,q));S=norm(sample(Sr,q));U=np.cross(T,S)
 a=angle+roll+ss*.39+.18*np.sin(8.*ss+1.31)
 w=step(.26,.037,P[:,2])
 a=mix(a,1.38*np.tanh(a/1.4),w)
 D=norm(np.cos(a)[:,None]*U+np.sin(a)[:,None]*S)
 r=sample(radius,q)
 root=P+D*(r*.774)[:,None]
 tail=np.sin(ss*11+2.1)+np.cos(ss*18+.3)+.53*np.sin(ss*31.3)
 lumps=1+.088*tail+.122*np.sin(4*a+ss*7)-.108*np.cos(ss*14+1.23)
 form=(.49+.51*(1.-np.abs(ss)**3.7))*(.98+.095*np.cos(ss*6.4-.4))
 if typ in [2,3,5]:form=.23+.77*form
 fade=step(.32,.995,(-ss if second else ss))
 form*=(1.-(.31 if typ!=3 else .17)*fade)
 if second:form*=.926 if typ!=3 else .989
 body=np.maximum(.00018,vol*form*lumps*(1.+.084*np.sin(ss*13.-.88)+.061*np.sin(ss*21.26+3.4*a)))
 # A side-facing sprout turns up before meeting the paper.
 clearance=step(.21,.024,root[:,2])
 rise=clearance*np.maximum(.0,-D[:,2]+.21)
 Ds=D.copy();Ds[:,2]+=.66*rise
 Ds+=S*(np.tanh(4.*np.sin(a))*.33*rise)[:,None];Ds=norm(Ds)
 W=norm(np.cross(T,Ds))
 lean=T*(.29*ss-.24*velo+sway*.16)[:,None]+W*(.061*np.sin(phase*7.8+ss*13.5)+.19*roll)[:,None]
 spread=Ds+.36*lean
 return rng,ss,body,root,Ds,spread,T,W,lean,phase,group,vol,velo,sway
def colorpick(rng,colors,t):
 vals=np.array(colors);v=sat(t)*(len(vals)-1.00001);i=v.astype(int)
 return mix(vals[i],vals[i+1],(v-i)[:,None])
def repeat_color(co,shape):
 return np.broadcast_to(co,shape)
def carpet(f,second):
 short='远枝' if second else '近端'
 n=345 if second else 690
 rng,s,b,root0,D,G,T,W,lean,phase,group,vol,speed,sway=place(f,n,2304,second,0)
 rnd=lambda *shape:rng.random(shape)
 k=7;l=9
 L=b*(.058+.066*rnd(n))
 R=b*(.022+.037*rnd(n))
 hh=np.linspace(0,np.pi,k)[None,:,None]
 aa=tau*np.arange(l)[None,None,:]/l+1.17*phase[:,None,None]
 off=G[:,None,:]*(L[:,None,None]*(.674-.432*np.cos(hh)))
 ca=T[:,None,None]*np.cos(aa)[...,None]+W[:,None,None]*np.sin(aa)[...,None]
 body=root0[:,None,None]+off[:,:,None]+ca*((.71+.46*rnd(n,k,l))*np.sin(hh)*R[:,None,None])[...,None]
 tint=colorpick(rng,[[.018,.015,.006],[.024,.044,.008],[.044,.074,.011],[.096,.107,.022]],rnd(n))
 rawcolor=tint[:,None,None]*(.60+.77*rnd(n,k,l,1))
 geo(short+' · 苔垫',clamp_floor(body),lambda:tube_faces(k,l,n),mossmat,lambda:rawcolor)
 # rosettes with short lanceolate leaves, tawny at the root
 copies=27;m=n*copies
 p=np.arange(m)//copies;u=rnd(m)
 phi=tau*rnd(m);p1=np.cos(phi)[:,None]*T[p]+np.sin(phi)[:,None]*W[p]
 a0=root0[p]+(G[p]*(.62+.37*u)[:,None])*L[p,None]+p1*R[p,None]*(rnd(m,1)**.57)
 ax=norm(G[p]+.32*lean[p]+p1*rng.uniform(.13,1.17,(m,1))+.075*Z)
 across=norm(np.cross(ax,T[p]*np.cos(phi)[:,None]+W[p]*np.sin(phi)[:,None]))
 len0=(.008+.030*rnd(m))*b[p]
 w0=(.0017+.0041*rnd(m))*b[p]
 v=np.array([0.,.27,.67,1.])[None,:,None]
 width=np.array([.34,1.,.726,.012])[None,:,None]
 center=a0[:,None]+len0[:,None,None]*(v*ax[:,None]+v*v*(.18*p1+.16*Z)[:,None])
 edges=center[:,:,None]+(width*w0[:,None,None])[:,:,None]*across[:,None,None]*np.array([-.85,.91])[None,None,:,None]
 c1=colorpick(rng,[[.022,.045,.006],[.06,.093,.008],[.12,.142,.019],[.158,.183,.04],[.286,.235,.069]],.63*rnd(n)[p]+.37*rnd(m))
 geo(short+' · 苔叶',clamp_floor(edges),lambda:grid(m,4,2),mossmat,lambda:np.broadcast_to(c1[:,None,None,:]*(.27+.913*v[:,:,None]),edges.shape))
def leafplates(name,rng,A,direction,across,length,width,clrs,kind=0,fold=.18,more=0):
 n=len(A)
 rows=25 if kind==4 else 13 if kind==1 else (9 if kind==0 else 7)
 cols=7 if kind in (0,1,4) else 5
 fwd=norm(direction);side1=norm(across-fwd*np.sum(fwd*across,axis=1)[:,None])
 normal=norm(np.cross(fwd,side1))
 # Consistent botanical folding about a midrib with an uneven margin.
 # Winding follows the petiole continuously as it turns.
 fac=1 if kind==1 else .65
 u=np.linspace(0.,1.,rows)[None,:,None]
 v=np.linspace(-1.,1.,cols)[None,None,:] if cols==7 else np.array([[[-1.,-.42,0.,.42,1.]]])
 if cols==7:v=np.array([[[-1.,-.75,-.14,0.,.14,.75,1.]]])
 twist=rng.uniform(-.76,.69,(n,1,1))*(u-.17)
 cross=side1[:,None]*np.cos(twist)+normal[:,None]*np.sin(twist)
 nor=normal[:,None]*np.cos(twist)-side1[:,None]*np.sin(twist)
 arch=rng.uniform(-.108,.29,(n,1,1));bend=rng.normal(.0,.105,(n,1,1))
 center=A[:,None]+length[:,None,None]*(fwd[:,None]*u+4*arch*u*(1.-u)*normal[:,None]*.57+bend*u*u*side1[:,None]-(u**3)*rng.uniform(-.055,.21,(n,1,1))*Z)
 margin=rng.uniform(.93,1.06,(n,rows,1))
 if kind==2:margin*=1.+.063*np.cos(u*6.15*np.pi)
 if kind==4:
  profile=(np.maximum(0,np.sin(np.pi*(u**.906)))**.837)*(1.141-.44*u)
  profile*=1.+.076*np.cos(u*20.*np.pi)*np.sin(u*np.pi)
 elif kind==0:profile=(np.sin(np.pi*u)**.69)*(.54+.87*u)
 elif kind==1:profile=(np.sin(np.pi*(u**1.4))**.69)*(.53+.895*u)
 elif kind==2:profile=(np.sin(np.pi*(u**.73))**.6)*(1.39-.75*u)
 else:profile=(np.sin(np.pi*(u**1.18))**.6)*(.44+1.04*u)
 profile=np.maximum(.016,profile)*margin
 w=width[:,None,None]*profile
 rnd=rng.uniform(-.095,.11,(n,rows,1))
 wrinkled=w*(.99+v*rnd)
 crimp=(np.abs(v)**1.57*fold+np.power(1-np.abs(v),19)*.057)*wrinkled
 p=center[:,:,None]+(v*wrinkled)[:,:,:,None]*cross[:,:,None]+crimp[:,:,:,None]*nor[:,:,None]
 # New leaves are lighter at the edge. Vein remains physically narrow.
 vscale=.747+.38*u+.163*np.power(abs(v),9)+(.276 if kind==1 else .17)*np.power(1.-abs(v),13)
 col=clrs[:,None,None]*vscale[:,:,:,None]
 new=name not in active_plants
 geo(name,clamp_floor(p),lambda:grid(n,rows,cols),fernmat if kind==2 else leafmat,lambda:col)
 if new:
  # Local vein coordinates stay glued to each leaf as its stem bends.
  uv=np.empty((n,rows,cols,3),np.float32);uv[...,0]=u;uv[...,1]=v;uv[...,2]=0
  m=active_plants[name].data
  a=m.attributes.new('blade','FLOAT_VECTOR','POINT')
  a.data.foreach_set('vector',uv.ravel())
def maturity(f,sec,typ,s,phase):
 # Roots first. A smaller generation of rounded leaves opens on the pinch.
 pr=(np.sin(s*25.19+phase*7.03)+1.)*.5
 if sec:
  first={4:184,1:190,2:213,3:206,5:211}[typ]
  onset=first+pr*13.+s*4.
  width={4:13,1:19,2:16,3:21,5:23}[typ]
 else:
  first={4:48,1:54,2:63,3:59,5:64}[typ]
  onset=first+pr*12.+s*3.
  if typ in [2,3,5]:onset=np.where(pr>.7,61.+pr*9.+s*3.,onset)
  width={4:16,1:17,2:19,3:23,5:23}[typ]
 return (f-onset)/width
def branchlets(f,sec,typ=1):
 # Three layers of branching phyllotaxis, each with a distinct habit.
 short=('远梢' if sec else '近端')+['',' · 黄杨细叶',' · 返青阔叶',' · 直立叶',' · 软叶蕨藓',' · 柔梢'][typ]
 n=int({1:718,2:57,4:559,5:98}[typ]*(.53 if sec else 1.))
 rng,s,b,root0,D,G,T,W,lean,phase,group,vol,velo,sway=place(f,n,1231+typ*157,sec,typ,stiff=.21 if typ==4 else .63)
 def U(a,b):return rng.uniform(a,b,n)
 birth=maturity(f,sec,typ,s,phase)
 b=b*(.037+.963*step(-.22,.86,birth))
 seg=13
 t=np.linspace(0,1,seg)[None,:,None]
 lenstem=b*U(*{1:(.120,.224),2:(.165,.253),4:(.089,.151),5:(.208,.33)}[typ])
 if typ==5:lenstem*=.98+.22*np.sin(7*s+.56)
 ft=U(-.72,.73)
 sunward=U(.21,.71)
 if typ==5:sunward+=.22
 turn=norm(D*.9+T*ft[:,None]+lean*.96+sunward[:,None]*Z+W*U(-.43,.48)[:,None])
 bend=(.17*sway-.077*velo)[:,None]*T+W*U(-.113,.144)[:,None]
 basepath=root0[:,None]+lenstem[:,None,None]*(G[:,None]*(t-t*t)+turn[:,None]*t*t+(.14*Z+lean[:,None]*.21)*np.sin(np.pi*t)+bend[:,None]*np.sin(1.71*np.pi*t))
 basepath=clamp_floor(basepath)
 thickness=(.00318 if typ in [2,5] else .00215)*b[:,None]*(1.18-.785*t[:,:,0])*U(.71,1.24)[:,None]
 cs=colorpick(rng,[[.046,.037,.013],[.076,.088,.020],[.173,.154,.038],[.238,.207,.082]],U(0,1))
 stem=skins(basepath,thickness)
 geo(short+' / 枝轴',stem,lambda:tube_faces(seg,5,n),stemmat,lambda:np.broadcast_to(cs[:,None,None,:]*(.61+.67*t[:,:,None]),stem.shape))
 # Alternating pairs are attached to the true stem curve, including the tips.
 count={1:8,2:5,4:11,5:12}[typ]
 m=count*n
 each=np.arange(m)//count
 i=(np.arange(m)%count);sgn=(-1.)**i
 def V(a,b):return rng.uniform(a,b,m)
 s0=(i//2+V(.0,.35))/(count//2+1)
 along={1:.37,2:.52,4:.23,5:.30}[typ]
 u0=(along+s0*(1.-along))
 u0[i==count-1]=.997
 a=u0*(seg-1.001);h=a.astype(int)
 L=basepath[each,h];R=basepath[each,h+1];stem=nrm=norm(R-L)
 A=mix(L,R,(a-h)[:,None])
 # Parallel transport from a persistent root frame to each petiole.
 B=norm(np.cross(W[each],stem)+.03*T[each]);C=norm(np.cross(stem,B))
 phi0=U(0,tau)[each]
 phi=phi0+(i//2)*{1:1.55,2:2.137,4:.94,5:.61}[typ]+V(-.31,.31)
 E=(np.cos(phi)[:,None]*B+np.sin(phi)[:,None]*C)*sgn[:,None]
 Fw=norm(np.cross(E,stem))
 dirn=norm(E*V(.49,.99)[:,None]+stem*V(.11,.77)[:,None]+Z*V(.04,.54)[:,None])
 mask=i==count-1
 dirn[mask]=norm(.25*E[mask]+.95*stem[mask]+.13*Z)
 open0=step(.11,.96,birth[each]-.22*s0)
 dirn=norm(mix(stem+.05*E,dirn,(.18+.82*open0)[:,None]))
 cross=norm(Fw+V(-.66,.59)[:,None]*stem)
 large=b[each]*V(.68,1.17)*(.72+.27*np.sin(np.pi*s0)+.17*(i==count-1))
 lens=large*V(*{1:(.026,.051),2:(.059,.093),4:(.017,.043),5:(.019,.055)}[typ])
 widths=lens*V(*{1:(.189,.343),2:(.23,.451),4:(.085,.181),5:(.146,.311)}[typ])
 widths*=.133+.867*open0
 pal={1:[[.027,.048,.012],[.074,.121,.028],[.182,.217,.082],[.302,.326,.159],[.484,.449,.257]],
      2:[[.028,.039,.011],[.055,.086,.017],[.122,.172,.034],[.188,.251,.065],[.316,.325,.111]],
      4:[[.005,.016,.004],[.027,.052,.006],[.068,.11,.011],[.158,.175,.036],[.174,.143,.036]],
      5:[[.028,.071,.017],[.134,.189,.05],[.221,.261,.106],[.346,.346,.145],[.46,.404,.223]]}[typ]
 choice=U(0,1);hue=rng.random(56)[group]
 tone=(.118 if typ in [1,5] else .003)+.263*choice[each]+.558*hue[each]+.14*V(0,1)+.278*(u0-.546)
 clr=colorpick(rng,pal,tone)*V(.739,1.286)[:,None]
 leafplates(short+' / 叶片',rng,A,dirn,cross,lens,widths,clr,{1:0,2:1,4:2,5:3}[typ],fold=.24 if typ==4 else .185)
def fronds(f,sec):
 short='远梢 · 羽叶蕨' if sec else '近端 · 羽叶蕨'
 n=17 if sec else 32
 rng,s,b,root0,D,G,T,W,lean,phase,group,vol,velo,sway=place(f,n,6391,sec,3,stiff=.86)
 def U(a,b):return rng.uniform(a,b,n)
 birth=maturity(f,sec,3,s,phase)
 grow=step(-.20,1.,birth)
 b=b*(.046+.954*grow)
 m=43
 t=np.linspace(0,1,m)[None,:,None]
 ext=U(.237,.442);ext[:5]=[.386,.441,.508,.50,.403]
 if sec:ext[:5]=[.378,.394,.577,.51,.407]
 # The leading fern stands proud and the outer rachis is turned downward.
 L=b*ext
 y=U(-.55,.55)
 q=U(-1.,1.);q[:5]=[-1.0,-.71,.23,.66,.91]
 H=norm(norm(T*q[:,None]+W*y[:,None])+.22*lean)
 init=norm(G+.81*Z+H*.21)
 end=norm(.72*H+G*.46-.54*Z+T*sway[:,None]*.24)
 curl=U(.006,.14)[:,None,None]+(1.-sat(vol))[:,None,None]*.44
 direction=norm(init[:,None]*(1.-t)+end[:,None]*t+t**3*lean[:,None]*.38-(Z+.1*end[:,None])*curl*(t**9)*4.61)
 # Crozier unfurls from the base toward the tip, in the plane of the frond.
 bendaxis=norm(-T*y[:,None]+W*q[:,None])
 phi=4.75*sat((t-.22-.58*grow[:,None,None])/.71)**2*(1.-grow[:,None,None])
 direction=norm(direction*np.cos(phi)+np.cross(bendaxis[:,None],direction)*np.sin(phi)+bendaxis[:,None]*np.sum(direction*bendaxis[:,None],axis=2,keepdims=True)*(1.-np.cos(phi)))
 dpos=direction*L[:,None,None]/(m-1)
 path=clamp_floor(root0[:,None]+np.cumsum(dpos,axis=1)-dpos[:,:1])
 radius=b[:,None]*(.00332-.00254*t[:,:,0])
 rc=skins(path,radius,N=6)
 clr=colorpick(rng,[[.039,.07,.014],[.125,.182,.05],[.275,.252,.077]],U(0,1))
 geo(short+' / 叶轴',rc,lambda:tube_faces(m,6,n),stemmat,lambda:np.broadcast_to(clr[:,None,None],rc.shape))
 # Pinnate leaves have a mild twist. Align their plane to each curved midrib.
 count=38
 ia=np.repeat(np.arange(n),count);ii=np.tile(np.arange(count),n)
 sig=(-1.)**ii
 r=(ii//2+rng.uniform(.0,.3,len(ii)))/(count//2)
 val=(.245+.754*r)*(m-1);k=val.astype(int)
 A=mix(path[ia,k],path[ia,k+1],(val-k)[:,None])
 ax=norm(path[ia,k+1]-path[ia,k])
 v=norm(-T*y[:,None]+W*q[:,None])[ia]
 v=norm(v-np.sum(v*ax,axis=1)[:,None]*ax)
 v2=np.cross(ax,v)
 wave=(.17*np.sin(r*3.4+phase[ia])+r*.76+U(-.95,.56)[ia])[:,None]
 trans=v*np.cos(wave)+v2*np.sin(wave)
 off=norm(trans*sig[:,None]+ax*(.21+.43*r[:,None])+np.cross(ax,trans)*rng.uniform(-.22,.31,(len(ia),1)))
 width=norm(np.cross(np.cross(ax,trans),off))
 ln=L[ia]*(.033+.101*np.sin(np.pi*(r**.77))**.87)*(1.-.29*r)*rng.uniform(.78,1.235,len(ia))
 ln*=.103+.897*step(.1,.975,birth[ia]-.265*r)
 w=ln*rng.uniform(.148,.239,len(ia))
 tone=.69*U(.096,.97)[ia]+.35*r+rng.uniform(-.10,.081,len(ia))
 pal=[[.018,.027,.006],[.04,.064,.009],[.074,.129,.022],[.157,.224,.055],[.243,.276,.079]]
 leafplates(short+' / 羽片',rng,A,off,width,ln,w,colorpick(rng,pal,tone),kind=2,fold=.23)
# Woody shoots are attached to separate forks. Each explodes into smaller
# laterals at different dates; the parent wood and the travelling layer remain.
# (fork index, fraction on fork, start frame, duration, final length,
#  principal direction, droop, number of side shoots, relative leaf size)
FLUSH=[
 (13,.84, 60,34,.253, -.33, .28, .96,.15,3,.81),
 ( 0,.93, 74,51,.286, -.86,-.08, .71,.43,3,.91),
 (-1,.107,82,63,.223, -.25,-.72, .53,.37,2,.77),
 ( 1,.86, 92,48,.401, -.39, .32, .87,.14,4,1.05),
 ( 3,.79,109,46,.317, -.88, .20, .63,.29,3,.94),
 ( 4,.76,121,53,.304,  .34,-.94, .46,.48,3,.86),
 (-1,.351,119,39,.213, .61, .35, .74,.19,2,.71),
 ( 5,.95,130,54,.385, -.62, .12, .85,.17,5,.97),
 (14,.85,145,47,.236, .35, .41, .67,.15,3,.83),
 ( 6,.88,156,60,.251, .38,-.6,  .40,.64,3,.69),
 ( 8,.70,162,56,.342, -.25, .56, .98,.05,3,.88),
 ( 9,.88,176,51,.268, -.23, .12, .98,.24,3,.91),
 (10,.75,180,54,.347,  .74, .11, .78,.18,4,.85),
 (12,.84,184,60,.247, 1.0,-.21, .6,.42,3,.81),
 (-1,.917,191,53,.238,  .63,.31,.84,.26,2,.73),
 (-1,.669,196,51,.326,  .31,-.68,.67,.48,4,.81),
 (-1,.491,204,44,.248, -.86,-.46,.48,.62,3,.72),
 (-1,.273,217,44,.413, .44, .07,.94,.19,4,.96),
 (-1,.062,225,42,.254,-.76, .29,.96,.14,3,.86),
]
def leafy_wood(f):
 rng=np.random.default_rng(34243)
 cfg=np.array(FLUSH)
 n=len(cfg)
 def rand(a,b,N=n):return rng.uniform(a,b,N)
 origins=[]
 for fork,q,*_ in FLUSH:
  track=trees[fork][0] if fork>=0 else line
  origins.append(track[round(q*(len(track)-1))])
 roots=np.array(origins)
 birth=cfg[:,2];dur=cfg[:,3];length=cfg[:,4];bias=norm(cfg[:,5:8]);droop=cfg[:,8]
 count=cfg[:,9].astype(int);scale=cfg[:,10]
 steps=31
 u=np.linspace(0.,1.,steps)[None,:,None]
 def ease(p):
  return step(0.,1.,p)+.068*np.sin((p-1)*7.4)*np.exp(-np.maximum(p-1,0.)*3.2)*step(.97,1.19,p)
 def form(P,H,L,down,age,phase,is_side=False):
  M=len(P)
  N=norm(np.cross(H,rand(.31,.64,M)[:,None]*X+Y*.21+Z))
  B=norm(np.cross(N,H))
  growth=.001+.999*ease(age/.80)
  wind=(.094*np.sin((age-.53)*7.7+phase)*np.exp(-np.maximum(age-.66,0.)*2.)+.013*np.sin(.22*f+P[:,0]*9+P[:,1]*3.)*(1.-step(249,277,f)))
  p=u*growth[:,None,None]
  bend1=np.sin(p*4.8+phase[:,None,None])*.117+np.sin(p*13.1+phase[:,None,None]*4.21)*.069
  bend2=np.cos(p*7.2+phase[:,None,None]*1.5)*.144+np.sin(p*17.6+phase[:,None,None]*1.175)*.049
  direction=norm(H[:,None]+N[:,None]*(bend1+p**2*wind[:,None,None])+B[:,None]*bend2+( .35*(1.-p)**3-p**2*down[:,None,None]*1.64)*Z)
  # Closed tips relax while new wood advances. The base never slides.
  direction=norm(direction+.33*u**5*(1.-step(.45,.98,age))[:,None,None]*B[:,None])
  s=(direction[:,1:]+direction[:,:-1])*.5*(L*growth/(steps-1))[:,None,None]
  return clamp_floor(P[:,None]+np.concatenate([np.zeros((M,1,3)),np.cumsum(s,axis=1)],axis=1))
 # The travelling canopy feeds one fork after the next. Old tips fold as the
 # green passes and unfurl again on the return. A younger patch remains far away.
 axis=np.array([.165,.091,.107,.298,.344,.448,.351,.564,.62,.735,.813,.869,.875,.946,.917,.669,.491,.273,.062])
 wave=crawl(f-2.1+1.23*np.sin(np.arange(n)*5.77))
 width=curve([(57,.065),(75,.242),(91,.224),(118,.249),(141,.262),(178,.245),(198,.263),(225,.278),(246,.267)],f)
 proximity=1.-step(width*.45,width*1.33,np.abs(axis-wave))
 near=step(52.+rand(3.,10.)+axis*7.,74.+axis*8.,f)
 a=.025+1.16*near*proximity
 a*=1.-.138*step(81.,92.,f)*step(105.,92.,f)
 stay=step(191.+11*axis+rand(-4.,4.),230.+axis*9.,f)*step(.569,.766,axis)*step(.996,.884,axis)
 # New leaves just behind the leading edge never appear on the bare half early.
 age=np.maximum(a,stay*1.13)+.028*np.sin(np.arange(n)*.82)*step(56,88,f)
 age+=np.where(f<190,0.,.15*step(233,265,f))
 length*=.85
 scale*=.938
 phase=rand(0,tau)
 main=form(roots,bias,length,droop,age,phase)
 def at(path,index,p):
  r=p*(steps-1.0001);k=r.astype(int)
  a=path[index,k];b=path[index,k+1]
  return mix(a,b,(r-k)[:,None]),norm(b-a)
 family=np.repeat(np.arange(n),count)
 h=len(family)
 rank=np.concatenate([np.arange(c) for c in count])
 q=.175+.715*(rank+rand(.05,.75,h))/count[family]
 base,ax=at(main,family,q)
 c1,c2=orient(ax)
 # Opposing ranks introduce depth and asymmetry into each fork.
 phi=phase[family]+rank*2.397+rand(-.41,.36,h)
 heading=norm(ax*rand(.29,.94,h)[:,None]+np.sin(phi[:,None])*c1+np.cos(phi[:,None])*c2+Z*.32)
 newlen=length[family]*rand(.34,.768,h)*(1.13-.52*q)
 ages=(age[family]-(.072+.53*q+rand(-.09,.065,h)))/rand(.398,.654,h)
 side=form(base,heading,newlen,rand(.049,.484,h),ages,phi,True)
 paths=np.vstack([main,side])
 allage=np.r_[age,ages]
 stem_id=np.r_[np.arange(n),family]
 sizes=np.r_[scale,scale[family]*rand(.62,.94,h)]
 m=len(paths)
 primary=(np.arange(m)<n)
 thick=np.where(primary,rand(.0051,.0084,m),rand(.0021,.0043,m))*sizes
 thick*=.0002+.9998*step(-.057,.61,allage)
 scale0=1.-u[:,:,0]
 r=thick[:,None]*(.15+.85*scale0**.91)*(.94+.087*np.sin(u[:,:,0]*31.+phase[stem_id,None]))
 xyz=skins(paths,r,N=8)
 basal=colorpick(rng,[[.074,.041,.012],[.116,.094,.021],[.147,.164,.036],[.235,.224,.068]],rand(0,.73,m))
 new=colorpick(rng,[[.068,.122,.018],[.166,.191,.042],[.27,.248,.082]],rand(.18,.97,m))
 colors=mix(basal[:,None],new[:,None],u**.69)
 geo('新梢 · 木质侧枝',xyz,lambda:tube_faces(steps,8,m),stemmat,lambda:np.broadcast_to(colors[:,:,None],xyz.shape))
 # Leaves appear in a spiral, opening from their central fold.
 num=np.where(primary,13,9)
 idx=np.repeat(np.arange(m),num);l=len(idx)
 pair=np.concatenate([np.arange(j) for j in num])
 q=(pair+rand(.16,.8,l))/num[idx];q[pair==num[idx]-1]=.994
 q=.217+.777*q
 A,tan0=at(paths,idx,q)
 phi=rand(.0,tau,m)[idx]+pair*2.392+rand(-.14,.16,l)
 # Side vector anchored at the parent stem so unfolding has no frame-to-frame jumps.
 tx,ty=orient(tan0)
 outer=norm(tx*np.cos(phi)[:,None]+ty*np.sin(phi)[:,None])
 leaf_age=(allage[idx]-(.109+.617*q+rand(-.019,.025,l)))/rand(.285,.492,l)
 bloom=step(-.04,.937,leaf_age)
 young=step(-.06,.618,leaf_age)
 pet_dir=norm(tan0*(.95-.64*bloom)[:,None]+outer*(.22+.77*bloom)[:,None]+Z*.126)
 pal=np.array([[.041,.074,.011],[.058,.097,.013],[.088,.159,.022],[.152,.212,.037],[.278,.349,.096],[.366,.356,.11]])
 light=rand(-.003,.47,m)[idx]+rand(-.15,.17,l)+.088+.457*q
 col=colorpick(rng,pal,light)*rand(.79,1.094,l)[:,None]
 sz=sizes[idx]*rand(.81,1.32,l)*(.8+.24*np.sin(q*2.88))*(1.-.38*q**6)
 dlen=sz*rand(.012,.027,l)*(.0001+.9999*young)
 tip=A+pet_dir*dlen[:,None]
 U=np.linspace(0,1,5)[None,:,None]
 pk=A[:,None]+(tip-A)[:,None]*U+Z*(.12*dlen)[:,None,None]*np.sin(np.pi*U)
 stems=skins(pk,(.0015*sz*(.0001+.9999*young))[:,None]*(1.06-.4*U[:,:,0]),N=5)
 geo('新梢 · 叶柄',stems,lambda:tube_faces(5,5,l),stemmat,lambda:np.broadcast_to((col[:,None,None]*.81),stems.shape))
 fold=.05+.95*bloom
 flick=np.sin(leaf_age*6.04+phi)*step(-.17,1.1,leaf_age)*np.exp(-2.9*np.maximum(leaf_age-.7,0))
 end=norm(pet_dir+outer*(.162+.63*bloom)[:,None]+Z*(rand(.031,.477,l)-.25*bloom+flick*.21)[:,None])
 # Wind the blade about its petiole; most laminae settle toward the light.
 lateral=norm(np.cross(tan0,outer))
 spin=rand(-.75,.78,l)
 across=norm(lateral+np.cross(end,lateral)*spin[:,None])
 acc=np.cross(Z,end)
 acc*=np.where(np.sum(acc*across,axis=1)>0,1.,-1.)[:,None]
 across=norm(.67*across+.74*bloom[:,None]*acc)
 lens=sz*rand(.066,.116,l)*(.000031+.999969*step(-.10,.78,leaf_age))
 wid=lens*rand(.217,.392,l)*fold
 leafplates('新梢 · 舒展嫩叶',rng,tip,end,across,lens,wid,col,kind=4,fold=.231)
def flora(f):
 showing.clear()
 if f>52:
  if f>=60:leafy_wood(f)
  for sec in [False,True]:
   if sec and f<=190:continue
   carpet(f,sec)
   for typ in [4,1,2,5]:branchlets(f,sec,typ)
   fronds(f,sec)
 for tag,obj in active_plants.items():
  if tag not in showing:obj.hide_render=True;obj.hide_viewport=True

# The camera and grasp have real, subframe-evaluable transform animation.
# Blender uses a 1-based timeline while the footage indices begin at zero.
def bind():
 bpy.context.preferences.edit.keyframe_new_interpolation_type='LINEAR'
 for obj,track in ((cam,data['camera']),(root,data['twig'])):
  obj.rotation_mode='QUATERNION'
  past=None
  for f,k in enumerate(track):
   if obj==root and f>data['land']+13:break
   a=mat4(k);rot=a.to_quaternion()
   if past is not None and rot.dot(past)<0:rot.negate()
   past=rot.copy()
   obj.location=a.translation;obj.rotation_quaternion=rot
   obj.keyframe_insert('location',frame=f+1)
   obj.keyframe_insert('rotation_quaternion',frame=f+1)
 for o in woodcol.objects:
  if o.type=='MESH':
   if entry>0:o.hide_render=True;o.keyframe_insert('hide_render',frame=1)
   o.hide_render=False;o.keyframe_insert('hide_render',frame=entry+1)
 root.scale=(scale0,)*3
 sc.frame_set(data['land']+1)
bind()
# Stable texture-space on every face, including the instant a bud is born.
flora(247)
flora(42)
def pointcoords(obj):
 v=np.empty(len(obj.data.vertices)*3,'f')
 obj.data.vertices.foreach_get('co',v)
 return v
def shutter(f):
 return float(np.interp(f,[14,20,24,28,35,40,42,50,78,84,101,122,142,180,193,214,237,282],[.37,.41,.34,.32,.29,.31,.31,.30,.29,.278,.262,.266,.26,.275,.273,.263,.273,.294]))
def optics(f):
 # Original sensor coverage and measured focus falloff. Distances use the scene's
 # 0.1 m scale. Motion blur includes the real hand-induced movement of the twig.
 d=cam.data.dof
 d.use_dof=bool(int(os.getenv('SPRING_LENS','1')))
 d.aperture_fstop=float(os.getenv('SPRING_FSTOP','3.8'))
 d.aperture_blades=8;d.aperture_rotation=.2
 d.focus_distance=max(.1,-(cam.matrix_world.inverted() @ root.matrix_world @ Vector(line[len(line)//2].tolist())).z)
 sc.render.use_motion_blur=bool(int(os.getenv('SPRING_BLUR','1')))
 sc.render.motion_blur_shutter=shutter(f)
def poses(f,mb=True):
 for o in active_plants.values():
  if o.data.shape_keys:o.shape_key_clear()
 sc.frame_set(f+1);position(f);b=beats[f];optics(b)
 if b<54 or b>=268 or f<1 or f>=282 or not mb or not sc.render.use_motion_blur or not bool(int(os.getenv('SPRING_DEFORM','1'))):
  flora(b);bpy.context.view_layer.update();return
 # Sample the same roots and laminae on either side of the exposure.
 # A centered difference produces a velocity shape, evaluated by Cycles at
 # shutter time. Each leaf therefore has its own motion, including its shadow.
 flora(beats[f-1])
 older={k:pointcoords(o) for k,o in active_plants.items() if k in showing}
 flora(beats[f+1])
 for k,o in active_plants.items():
  if k in showing and k in older:older[k]=(pointcoords(o)-older[k])*.5
 flora(b)
 for k,o in active_plants.items():
  if k not in older or k not in showing:continue
  co=pointcoords(o)
  basis_key=o.shape_key_add(name='当前几何',from_mix=False)
  vel=o.shape_key_add(name='快门行程',from_mix=False)
  vel.slider_min=-1.;vel.slider_max=1.
  vel.data.foreach_set('co',co+older[k])
  for step0 in (-1,0,1):
   vel.value=step0;vel.keyframe_insert('value',frame=f+1+step0)
  vel.value=0.
  if hasattr(o,'cycles'):
   o.cycles.use_deform_motion=True
 sc.frame_set(f+1);bpy.context.view_layer.update()

def compositor_tree():
 # Blender 5.3 uses an effects stack; 5.0-5.2 use compositing_node_group;
 # 4.5 still exposes the old scene compositor node tree.
 if hasattr(sc,'compositor_effects'):
  nt=bpy.data.node_groups.new('Shadow Catcher Split','CompositorNodeTree')
  if not any(getattr(s,'in_out',None)=='OUTPUT' for s in nt.interface.items_tree):
   nt.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor')
  effect=sc.compositor_effects[0] if sc.compositor_effects else sc.compositor_effects.new('Shadow Catcher Split')
  effect.node_group=nt
  if hasattr(effect,'enable_for_render'):
   effect.enable_for_render=True
  return nt
 if hasattr(sc,'compositing_node_group'):
  nt=bpy.data.node_groups.new('Shadow Catcher Split','CompositorNodeTree')
  if not any(getattr(s,'in_out',None)=='OUTPUT' for s in nt.interface.items_tree):
   nt.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor')
  sc.compositing_node_group=nt
  return nt
 sc.use_nodes=True
 return sc.node_tree
def file_output_socket(node):
 for sock in node.inputs:
  if sock.identifier!='__extend__' and sock.name!='':
   return sock
  if sock.identifier!='__extend__':
   return sock
 raise RuntimeError('File Output node has no writable input')
def split_catcher(out):
 # Let Cycles solve the light transfer on the paper independently of
 # the front RGBA coverage, retaining reflected green and warm bounce.
 vl=bpy.context.view_layer
 vl.cycles.use_pass_shadow_catcher=True
 vl.update_render_passes()
 sc.render.use_compositing=True
 nt=compositor_tree()
 nt.nodes.clear()
 layer=nt.nodes.new('CompositorNodeRLayers')
 layer.layer=vl.name
 print('LIGHT_LAYERS',[(x.name,x.enabled) for x in layer.outputs if x.enabled],flush=True)
 try:
  comp=nt.nodes.new('CompositorNodeComposite')
  nt.links.new(layer.outputs['Image'],comp.inputs['Image'])
 except RuntimeError:
  group_out=nt.nodes.new('NodeGroupOutput')
  nt.links.new(layer.outputs['Image'],group_out.inputs[0])
 sh=nt.nodes.new('CompositorNodeOutputFile')
 if hasattr(sh.format,'media_type'):
  sh.format.media_type='IMAGE'
 sh.format.file_format='OPEN_EXR';sh.format.color_depth='16';sh.format.color_mode='RGB';sh.format.exr_codec='ZIP'
 if hasattr(sh,'directory'):
  # 5.x concatenates file_name and the item name, so keep the item name empty
  # to preserve the 4.5 paper_####.exr filenames expected by the renderer.
  sh.directory=str(out);sh.file_name='paper_####'
  if not sh.file_output_items:
   sh.file_output_items.new('RGBA','')
  nt.links.new(layer.outputs['Shadow Catcher'],file_output_socket(sh))
 else:
  sh.base_path=str(out)
  sh.file_slots[0].path='paper_####'
  nt.links.new(layer.outputs['Shadow Catcher'],sh.inputs[0])
 return sh
def action():
 args=A[1:] or ['check']
 if args[0]=='motioncheck':
  for f in [31,41,42,53,90,100,123,167,195,245,260,280]:
   tm=time.time();poses(f)
   t=np.array(root.matrix_world)
   vee=[]
   for k,o in active_plants.items():
    if k not in showing:continue
    a=pointcoords(o).reshape(-1,3)
    assert np.isfinite(a).all()
    if o.data.shape_keys:
     b=pointcoords(o)
     o.data.shape_keys.key_blocks[-1].data.foreach_get('co',b)
     vee.append(np.linalg.norm((b.reshape(-1,3)-a)[::71],axis=1).max())
   sc.frame_set(f+1,subframe=.15)
   print('SHUTTER',f,'keyed',len(vee),'max',round(float(max(vee+[0.])),4),'grasp',round(float(abs(t-np.array(root.matrix_world)).max()),5),'time',round(time.time()-tm,3),flush=True)
  return
 if args[0]=='check':
  for f in [25,42,72,112,176,250]:
   position(f)
   if 'flora' in globals():flora(beats[f])
   bpy.context.view_layer.update()
   print('GEOMETRY',f,sum(len(o.data.vertices) for o in sc.objects if o.type=='MESH' and not o.hide_render),len(sc.objects),crop(f))
  return
 if args[0]=='save':
  f=int(args[1]);poses(f,False)
  sc.render.use_border=False;sc.render.use_crop_to_border=False
  bpy.context.view_layer.update()
  bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args[2]),compress=True)
  return
 if not args[0].isidentifier():raise ValueError('The pass folder must be a simple name')
 if not (len(args)>3 and 1<=int(args[1])<=4096 and int(args[2]) in [25,50,100]):raise ValueError('Need pass name, samples, percent and frame range')
 hw=hardware()
 out=D/args[0];out.mkdir(exist_ok=True)
 sc.cycles.samples=int(args[1]);sc.render.resolution_percentage=int(args[2])
 sc.cycles.adaptive_threshold=float(os.getenv('SPRING_NOISE','.011'))
 sc.cycles.adaptive_min_samples=min(int(args[1]),int(os.getenv('SPRING_MIN','12')))
 if hasattr(sc.cycles,'denoiser'):sc.cycles.denoiser='OPENIMAGEDENOISE'
 if hasattr(sc.cycles,'denoising_use_gpu'):sc.cycles.denoising_use_gpu=hw!='CPU'
 if hasattr(sc.cycles,'denoising_input_passes'):sc.cycles.denoising_input_passes='RGB_ALBEDO_NORMAL'
 collector=split_catcher(out)
 frames=[]
 for j in args[3:]:
  if '-' in j:
   a=list(map(int,j.split('-')));frames.extend(range(a[0],a[1]+1,a[2] if len(a)>2 else 1))
  else:frames.append(int(j))
 if not frames or not all(0<=x<283 for x in frames):raise ValueError('Invalid frames')
 for f in frames:
  if (out/'PAUSE').exists():break
  path=out/('%03d.exr'%f);meta=path.with_suffix('.json')
  shadowfile=out/('%03d.paper.exr'%f)
  if path.exists() and shadowfile.exists() and meta.exists():
   old=json.loads(meta.read_text())
   if old.get('signature')!=signature or old.get('pct')!=int(args[2]) or old.get('samples')!=int(args[1]):raise ValueError('Pick a fresh pass folder for a new script, setup or resolution')
   if path.stat().st_size==old['nbytes'] and shadowfile.stat().st_size==old['paper_bytes']:continue
  last=time.time()
  poses(f)
  bb=crop(f)
  set_crop(bb)
  bpy.context.view_layer.update()
  sc.render.filepath=str(path)
  try:
   bpy.ops.render.render(write_still=True)
  except RuntimeError as ex:
   if 'denois' not in str(ex).lower():raise
   print('USE_CPU_DENOISER',flush=True)
   sc.cycles.denoising_use_gpu=False
   bpy.ops.render.render(write_still=True)
  dt=time.time()-last
  assert path.is_file() and path.stat().st_size>1024
  info=dict(frame=f,signature=signature,motion=beats[f],crop=bb,width=sc.render.resolution_x,pct=sc.render.resolution_percentage,seconds=round(dt,2),nbytes=path.stat().st_size,device=hw,gpu=sc.get('runtime_gpu',''),samples=sc.cycles.samples,adaptive=bool(sc.cycles.use_adaptive_sampling),threshold=sc.cycles.adaptive_threshold,denoiser=sc.cycles.denoiser,blender=bpy.app.version_string)
  plane=out/('paper_%04d.exr'%(f+1))
  if not plane.is_file():raise RuntimeError([p.name for p in out.glob('paper*')])
  plane.replace(shadowfile)
  info['paper_bytes']=shadowfile.stat().st_size
  assert info['paper_bytes']>300
  meta.write_text(json.dumps(info));print('SPRING_FILE',info,flush=True)
  with (out/'timing.jsonl').open('a') as of:of.write(json.dumps(info)+'\n')
if __name__=='__main__':action()
