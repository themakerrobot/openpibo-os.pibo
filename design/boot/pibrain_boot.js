// piBrain 부팅 화면(LCD 240x320)을 그린다 — 직접 그린 SVG, 남의 그림·AI 생성 그림 없음
//   node design/boot/pibrain_boot.js <큰 그림.png>   (playwright 필요, 1920x2560 으로 나온다)
//   python3 -c "from PIL import Image,ImageFilter as F;Image.open('큰 그림.png').convert('RGB').resize((240,320),Image.LANCZOS).filter(F.UnsharpMask(.7,70,2)).save('../openpibo-os.pibrain/system/pibrain320.jpg',quality=95,subsampling=0)"
// 맨 위 들보(0~62)는 버전 글자·진행 표시 자리라 어둡게 둘 것
const {chromium}=require('playwright');const I='#3a2a24';let ci=0;
let o='';const add=x=>{o+=x};
const p=(d,f='none',w=4,e='',v='vol')=>{add(`<path d="${d}" fill="${f}" stroke="${I}" stroke-width="${w*.6}" stroke-linejoin="round" stroke-linecap="round" ${e}/>`);if(f!='none'&&v)add(`<path d="${d}" fill="url(#${v})"/>`)};
const cs=(d,dx=10,dy=14,b='s2',op=.42)=>add(`<path d="${d}" transform="translate(${dx} ${dy})" fill="#2b1a14" opacity="${op}" filter="url(#${b})"/>`);
const wood=(d,op=.55,k='wd')=>{ci++;add(`<clipPath id="c${ci}"><path d="${d}"/></clipPath><g clip-path="url(#c${ci})"><rect x="-10" y="-10" width="980" height="1300" filter="url(#${k})" opacity="${op}"/></g>`)};
const cyl=(d,op=1)=>add(`<path d="${d}" fill="url(#cy)" opacity="${op}"/>`);
const n=(d,f,op=1)=>add(`<path d="${d}" fill="${f}" opacity="${op}"/>`);
const l=(d,c=I,w=3,op=1)=>add(`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" opacity="${op}"/>`);
const R=(x,y,w,h,r=0)=>r?`M${x+r} ${y}H${x+w-r}Q${x+w} ${y} ${x+w} ${y+r}V${y+h-r}Q${x+w} ${y+h} ${x+w-r} ${y+h}H${x+r}Q${x} ${y+h} ${x} ${y+h-r}V${y+r}Q${x} ${y} ${x+r} ${y}Z`:`M${x} ${y}H${x+w}V${y+h}H${x}Z`;
const C=(x,y,r,q=r)=>`M${x-r} ${y}a${r} ${q} 0 1 0 ${2*r} 0a${r} ${q} 0 1 0 ${-2*r} 0Z`;
const sh=(d,op=.16)=>n(d,'#3a2348',op);
const hatch=(x,y,w,h,g=9)=>{let d='';for(let i=-h;i<w;i+=g){const a=Math.max(0,-i),b=Math.min(h,w-i);if(b>a)d+=`M${x+i+b} ${y+h-b}L${x+i+a} ${y+h-a}`}l(d,I,1.8,.35)};
// 벽 · 창 빛
n(R(0,0,960,800),'url(#wl)');n('M600 420L900 420L700 800H330Z','#fff3cf',.0);add('<path d="M600 420L900 420L640 800H270Z" fill="#fff0c0" opacity=".6" filter="url(#s3)"/>');
// 벽돌 몇 장(벗겨진 자리)
// 창
cs(R(596,92,320,310,6),12,16,'s2',.35);p(R(596,92,320,310,6),'#f3ecdc',5);n(R(616,112,280,266),'url(#sky)');add('<g filter="url(#s1)" fill="#fff" opacity=".9"><ellipse cx="664" cy="156" rx="34" ry="10"/><ellipse cx="684" cy="148" rx="20" ry="11"/><ellipse cx="850" cy="140" rx="30" ry="8"/></g>');
n('M616 200Q660 176 700 196T790 190T896 204V378H616Z','#dff0f0');
p(R(720,214,124,100),'#e7c9a0',3);p('M712 214L782 176L852 214Z','#c4604a',3);[[734,232],[768,232],[802,232],[734,268],[802,268]].forEach(q=>p(R(q[0],q[1],22,22),'#8fb9cf',2.5));p(R(768,270,26,44),'#8a5a3a',2.5);p('M782 176V150M782 150l22 7l-22 8','#e0533d',2.5);
n('M616 330Q660 306 720 318T896 312V378H616Z','#9cb87a');
const tree=(x,y,s,c)=>{p(`M${x-5*s} ${y}L${x-3*s} ${y-40*s}H${x+4*s}L${x+6*s} ${y}Z`,'#80583a',2.5);p(`M${x-34*s} ${y-44*s}Q${x-48*s} ${y-70*s} ${x-24*s} ${y-80*s}Q${x-20*s} ${y-108*s} ${x+6*s} ${y-102*s}Q${x+36*s} ${y-104*s} ${x+34*s} ${y-74*s}Q${x+50*s} ${y-50*s} ${x+26*s} ${y-38*s}Q${x} ${y-24*s} ${x-34*s} ${y-44*s}Z`,c,3);l(`M${x-16*s} ${y-60*s}q8 -6 14 0M${x+8*s} ${y-76*s}q8 -5 13 1M${x+4*s} ${y-50*s}q8 -5 13 1`,I,2,.6)};
tree(666,346,1,'#6e9c5a');tree(872,350,.86,'#7fa862');
n('M630 126L700 126L640 260Z','#fff',.35);p(R(749,108,14,274),'#f3ecdc',3);p(R(612,239,288,14),'#f3ecdc',3);n(R(763,114,4,262),'#2b1a14',.18);n(R(616,253,280,4),'#2b1a14',.18);p(R(616,112,280,266),'none',4);
p(R(580,396,352,22,4),'#e6d4b2',4);
// 창턱 화분
p('M620 396L614 356H666L660 396Z','#c86a44',3);p('M640 356Q606 330 622 300Q642 316 641 352Q640 306 664 292Q678 326 642 356Z','#5f9150',3);p('M842 396L838 364H890L886 396Z','#e9e2d2',3);p(C(864,340,24,26),'#7aa65a',3);l('M864 314V364M850 320Q844 340 852 362M878 320Q884 340 876 362',I,2);l('M838 376H889','#3f7fb0',5);
// 선반
cs(R(44,140,390,112),14,18,'s2',.3);cs(R(36,240,410,20),6,22,'s2',.45);p(R(36,238,410,20,3),'#b98352',4);wood(R(36,238,410,20,3),.7);l('M50 246H200M240 251H420',I,1.8,.4);p('M80 258V290L112 258ZM296 258V290L328 258Z','#8a5c38',3);
let x=48;[[24,112,'#3f6e9c'],[20,96,'#c9553d'],[30,120,'#e0b04a'],[18,104,'#5c8a5a'],[26,90,'#efe8d8'],[22,116,'#7a5a86']].forEach((b,i)=>{p(R(x,238-b[1],b[0],b[1],2),b[2],3);l(`M${x+5} ${238-b[1]+14}H${x+b[0]-5}M${x+5} ${238-b[1]+22}H${x+b[0]-5}M${x+b[0]/2} ${238-b[1]+36}V${222}`,i==4?I:'#fff7e0',2.4,.85);x+=b[0]+1});
p('M196 238L222 132L244 138L220 238Z','#d9713f',3);l('M224 146L236 149',"#fff7e0",3);
// 부품 상자 · 로봇 바퀴 모형 · 지구본
p(R(250,176,82,62,4),'#c8b28a',3.5);p(R(250,176,82,16,4),'#ad946a',3);p(R(272,202,38,20,2),'#f7f1e0',2.5);l('M278 209H304M278 215H296',I,2);p('M262 176V160H270V176M284 176L292 150L298 152L294 176M312 176V156','#8c97a0',3);
p(C(386,176,36),'#6da5c4',4);p('M362 160Q376 150 388 158Q392 172 378 178Q374 194 366 188Q356 174 362 160ZM396 176Q410 170 416 180Q412 198 398 198Q392 186 396 176Z','#86a861',2.5);l('M356 146Q420 130 424 190Q418 214 386 216',I,4);p('M368 238Q386 206 404 238Z','#8a5c38',3);
// 벽에 붙인 순서도 · 메모 · 공구
cs(R(52,276,132,96),6,8,'s1',.35);p(R(52,276,132,96),'#fbf7ea',3);l('M112 270l8 8',"#c9553d",9);p(C(118,292,26,9),'#f0c65a',2.5);l('M118 301V310M118 334V344M146 322H160V354H148',I,2.5);p('M118 309L148 322L118 335L88 322Z','#9cc3dc',2.5);p(R(92,345,54,18),'#d5e3c0',2.5);
cs('M204 282L248 278L252 322L208 326Z',4,6,'s1',.35);cs('M262 292L304 296L300 338L258 334Z',4,6,'s1',.35);cs('M334 290H440V360H334Z',5,9,'s1',.22);p('M204 282L248 278L252 322L208 326Z','#f4dc6e',2.5);l('M214 294L240 292M215 303L242 301M216 312L232 311',I,2.2);p('M262 292L304 296L300 338L258 334Z','#f0a98a',2.5);l('M270 306L294 308M269 316L288 318',I,2.2);
l('M326 282H440',"#7d5a3c",8);l('M326 282H440',I,2,.5);
p('M340 284V320L334 352Q340 362 348 352L344 320V284Z','#c9553d',2.5);l('M341 320V348','#e8e2d6',3);
p('M372 288Q360 300 372 312L376 322L366 362Q372 370 378 362L384 330L390 362Q396 370 402 362L392 322L396 312Q408 300 396 288L388 306H380Z','#5f7f99',2.5);
p(C(424,316,18),'#e5b44b',3);p(C(424,316,8),'#efe5d0',2.5);
// 벽시계
// 천장 등
l('M510 60V150',I,4);cs('M462 214Q466 158 510 150Q554 158 558 214Z',26,20,'s2',.22);p('M462 214Q466 158 510 150Q554 158 558 214Z','#d98f34',4);p('M462 214Q510 230 558 214Q510 200 462 214Z','#fff3c0',3);l('M478 196Q484 170 506 162','#ffe0a0',5,.8);add('<path d="M464 222L556 222L660 470H350Z" fill="#fff0b0" opacity=".5" filter="url(#s3)"/><ellipse cx="510" cy="212" rx="36" ry="7" fill="#fffbe0"/>');
// 들보(버전 글자 자리)
cs('M-10 40H970V62H-10Z',0,16,'s2',.45);p('M-10 -10H970V62H-10Z','#4a352b',4);wood('M-10 -10H970V62H-10Z',.6);l('M20 18Q200 10 420 20T940 14M0 42Q260 50 520 40T960 46M620 30H800',"#6b5146",2.5,.8);
// 책상 윗면
cs('M0 730H960V752H0Z',0,0,'s2',.45);p('M-10 752H970V912H-10Z','#cf9a60',5,'','dk');wood('M-10 752H970V912H-10Z',.75);l('M10 782Q300 776 560 786T950 780M0 830Q200 822 420 834M560 842Q760 834 950 846M20 878Q320 870 620 884T960 878',"#a87443",3,.6);
// 모니터
sh('M150 764H400L388 782H164Z',.2);cs(R(48,390,440,276,12),14,20,'s2',.45);cs('M176 760H390V772H176Z',10,8,'s1',.5);p('M246 660H306L314 744H238Z','#7b818c',4);p('M190 744H362L376 766H176Z','#8f959f',4);p(R(48,390,440,276,12),'#34353f',5);p(R(64,406,408,240,3),'#fbf8f0',3);
n(R(66,408,404,24),'#3f7fb8');[80,96,112].forEach(q=>n(C(q,420,4.500),'#fff'));l('M400 420H456','#fff',6);l('M66 432H470',I,2);n(R(66,433,46,212),'#e9e2d2');['#d1a909','#629a66','#0191f2','#c97a47','#958d69','#6791bb'].forEach((c,i)=>p(R(76,444+i*31,26,20,3),c,2));
const bk=(x,y,w,c,t)=>{p(`M${x} ${y+4}q0 -4 4 -4h12l5 6h12l5 -6h${w-42}q4 0 4 4v22q0 4 -4 4h-${w-42}l-5 6h-12l-5 -6h-12q-4 0 -4 -4z`,c,2.8);t.forEach(q=>p(R(x+q[0],y+9,q[1],13,5),q[2]||'#fff',2))};
p('M128 480H140V574H232V592H128Z','#629a66',2.8);bk(128,446,104,'#d1a909',[[56,34]]);bk(128,480,126,'#629a66',[[58,22],[90,24]]);bk(140,514,116,'#6791bb',[[54,42]]);bk(140,546,104,'#c97a47',[[54,20,'#e0533d']]);
l('M270 440V640',I,2,.5);[[286,452,['#8d4f9e',30],['#2a2730',46]],[286,468,['#8d4f9e',44],['#2f7d5b',34]],[302,484,['#2a2730',28],['#2866a8',50]],[302,500,['#2866a8',38],['#b5572c',24]],[302,516,['#8d4f9e',18],['#2a2730',52]],[318,532,['#2866a8',56]]].forEach(r=>{let x=r[0];r.slice(2).forEach(q=>{l(`M${x} ${r[1]}H${x+q[1]}`,q[0],5.500);x+=q[1]+12})});
// 모니터 속 카메라 창(컵 알아보기)
p(R(282,550,176,88,3),'#c6d5d6',2.8);n(R(284,612,172,24),'#c99c68');p('M340 578H382L378 620H344Z','#f7f4ec',2.5);l('M382 588q14 0 12 13t-15 12',I,4);l('M343 594H380','#c9553d',7);l('M328 584V568H346M386 568H404V584M404 612V628H386M346 628H328V612','#1f9d5a',5);n(R(326,552,42,15,2),'#1f9d5a');add('<text x=330 y=564 font-size=14 font-weight=700 fill="#fff">cup</text>');
n('M66 408H210L120 646H66Z','#fff',.13);add(`<path d="${R(64,406,408,240,3)}" fill="none" stroke="#1b1512" stroke-width="5" opacity=".35" filter="url(#s1)"/>`);
// 케이블
l('M480 640Q520 690 516 740Q520 790 590 780Q650 772 690 752',I,11);l('M480 640Q520 690 516 740Q520 790 590 780Q650 772 690 752','#4b4f5c',5);
// piBrain
sh('M620 788H866L852 806H636Z',.22);cs(R(532,446,398,280,20),16,22,'s2',.5);cs('M630 778H850V796H630Z',12,8,'s1',.55);p('M690 700H790V764H690Z','#2f79ad',4);p('M650 764H830L846 790H634Z','#2b6c9c',4);cyl('M690 706H790V764H690Z');cs('M690 706H790V716H690Z',0,4,'s1',.5);
p('M548 462H912Q930 462 930 480V704Q930 722 912 722H560Z','#28699a',4);p(R(532,446,382,262,20),'#469ad4',5);l('M552 460H880','#a8d8f4',5,.9);
p(R(566,470,166,212,8),'#15171d',4.500);l('M568 684H730M734 474V680','#9fd6f7',2.500,.7);n(R(576,480,146,192),'url(#cam)');n(R(576,620,146,52),'#b98d5e');
p('M622 672L620 628Q600 606 606 588Q616 578 628 592L616 524Q618 510 630 512Q640 514 641 526L650 578L664 520Q670 508 681 512Q691 518 687 531L676 588Q698 588 696 612Q692 636 678 646L680 672Z','#eab98f',3);
l('M650 654L634 600L628 524M650 654L660 596L678 522M650 654L612 594M650 654L686 612','#178a5a',4);[[650,654],[634,600],[631,562],[628,524],[660,596],[669,560],[678,522],[612,594],[686,612]].forEach(q=>p(C(q[0],q[1],5.500),'#fff',2.6));
cs(C(816,506,27),3,5,'s1',.45);p(C(816,506,27),'#1d2028',4);p(C(816,506,19),'url(#lens)',2.500);n(C(808,498,5),'#fff');
add('<circle cx="878" cy="568" r="40" fill="#ff6a4a" opacity=".55" filter="url(#s2)"/>');p(R(858,548,40,40,5),'#ff5f4a',3.500);n(R(866,556,14,12,3),'#ffd9c9');
[[812,596],[772,636],[812,676],[852,636]].forEach(b=>{cs(C(b[0],b[1],19),3,6,'s1',.5);p(C(b[0],b[1],19),'url(#btn)',3)});l('M746 474H770M746 484H762','#d8eefb',3);
// 책상 위 물건 — 컵 · 장난감 차 · 공책 · 연필
sh('M820 886Q880 876 930 888L916 899H826Z');cs('M816 868H884V888H816Z',18,4,'s1',.5);p('M812 800H886L880 884Q848 896 818 884Z','#f7f4ec',4);p('M886 816Q918 814 912 842Q906 864 882 862','none',9);l('M886 816Q918 814 912 842Q906 864 882 862','#f7f4ec',3);p(C(849,801,37,9),'#f7f4ec',3);n(C(849,803,31,6.500),'#4e2e1c');n('M815 828L884 828L882 850L817 850Z','#c9553d');l('M815 828H884M817 850H882',I,1.500);cyl('M812 804H886L880 884Q848 896 818 884Z');l('M838 786q-8 -12 2 -22t0 -22M860 786q-8 -12 2 -22',I,2.500,.45);
cs('M618 830L760 816L790 892L640 902Z',6,7,'s1',.42);p('M618 830L760 816L790 892L640 902Z','#f8f4e8',3.500);l('M640 846L672 843M644 858L680 855M690 838L742 833L750 858L700 863ZM704 852a8 8 0 1 0 .1 0M734 848a8 8 0 1 0 .1 0M652 876L764 867',I,2.500);l('M624 836l-10 3M630 852l-10 3M636 868l-10 3M642 884l-10 3',I,3);cs('M742 890L800 838L808 846L750 898Z',4,6,'s1',.4);p('M742 890L800 838L808 846L750 898L738 902Z','#e0b04a',2.8);
cs('M604 806L734 776L734 790L606 816Z',4,8,'s1',.45);p('M668 792L604 806L606 814L670 800Z','#8f959f',2.8);p('M668 786L724 772Q734 772 734 780Q734 788 726 790L672 804Z','#d9653f',3);[[772,820],[790,836],[776,846]].forEach(q=>p(C(q[0],q[1],5),'#b9bec6',2.2));
// 책상 앞면
p('M-10 910H970V1090H-10Z','#a06a3c',5,'','dk');wood('M-10 910H970V1090H-10Z',.7);cs('M0 906H960V914H0Z',0,8,'s1',.5);n('M0 906H960V912H0Z','#f0c890',.8);l('M0 926H960',I,2,.4);p(R(640,944,280,92,5),'#b27a48',4);wood(R(640,944,280,92,5),.6);p(R(752,978,58,14,7),'#5f646d',3);l('M656 962H740M820 1018H900M30 970Q90 962 130 974',"#83572f",2.500,.7);
// 학생(뒷모습)
sh('M60 1090Q80 930 250 900Q470 930 540 1090Z',.2);
cs('M56 1100Q62 962 120 930Q180 902 226 890H322Q380 902 428 932Q476 966 480 1100Z',16,-4,'s3',.5);p('M56 1100Q62 962 120 930Q180 902 226 890H322Q380 902 428 932Q476 966 480 1100Z','#3f5f86',5);add('<g filter="url(#s1)" fill="none" stroke="#1d3048" stroke-width="9" opacity=".5" stroke-linecap="round"><path d="M120 1040Q140 980 176 960M150 1060Q176 1010 220 1000M392 1040Q384 990 350 964M320 1030Q330 1000 316 984"/></g><g filter="url(#s1)" fill="none" stroke="#86a9d0" stroke-width="8" opacity=".55" stroke-linecap="round"><path d="M96 990Q112 950 160 934M390 936Q430 950 450 990"/></g>');
cs('M196 896Q270 960 352 896Q372 930 340 958Q272 1002 206 958Q178 930 196 896Z',2,12,'s1',.5);p('M196 896Q270 960 352 896Q372 930 340 958Q272 1002 206 958Q178 930 196 896Z','#34506f',4);l('M222 930Q272 962 330 930',I,2.500,.6);
// 오른팔(들어 올림) · 브이
add('<g transform="translate(-14 12)">');p('M420 940Q462 950 482 984L506 884Q528 872 556 886L548 1010Q536 1060 486 1056Q436 1040 412 1010Z','#3f5f86',5);l('M482 984Q492 1010 512 1012M500 906Q526 896 552 906',I,2.800,.7);
p('M506 886L504 838Q488 820 490 798Q498 788 508 798L494 734Q494 720 506 719Q517 719 520 731L532 780L542 722Q547 709 559 711Q570 715 568 728L562 788Q578 792 574 816Q570 836 556 846L554 886Q530 876 506 886Z','#e6ae84',4.500);l('M532 784Q530 800 520 806M546 796Q556 800 560 812M512 802Q524 812 520 824',I,2.600,.7);
add('</g>');
// 머리 — 헤드폰
p('M236 850H312V908Q274 930 236 908Z','#d99f76',4);cs('M236 880H312V900H236Z',0,4,'s1',.55);p('M180 800Q176 700 272 694Q370 698 366 802Q364 862 322 882Q274 902 224 882Q184 862 180 800Z','#2e2320',4);{let h='';for(let k=0;k<60;k++){const a=k*2.399,q=.25+.62*((k*37)%60)/60,x0=272+Math.cos(a)*88*q,y0=772+Math.sin(a)*(Math.sin(a)>0?100:70)*q,x1=272+Math.cos(a+.16)*88*(q+.26),y1=776+Math.sin(a+.16)*(Math.sin(a)>0?100:70)*(q+.26);if(y1<706||y1>876)continue;h+=`M${x0} ${y0}Q${(x0+x1)/2+6} ${(y0+y1)/2} ${x1} ${y1}`}for(let k=0;k<11;k++)h+=`M${206+k*13} ${846+(k%3)*4}q2 14 ${k<5?6:-4} ${24+(k%2)*6}`;add(`<path d="${h}" fill="none" stroke="#6b5248" stroke-width="2.200" opacity=".6"/><path d="M214 754Q262 716 326 746Q300 776 262 772Q226 772 214 754Z" fill="#a58b7c" opacity=".4" filter="url(#s2)"/>`)}
l('M176 796Q170 684 272 678Q376 684 370 798',I,17);l('M176 796Q170 684 272 678Q376 684 370 798','#e2dccd',9);p(R(156,778,38,68,16),'#d9653f',4.500);p(R(352,778,38,68,16),'#d9653f',4.500);l('M166 796V828M380 796V828','#f3a488',4);
// 간판
n(R(-10,1090,980,200),'#6d5140');l('M0 1130H30M936 1150H960M0 1210H24M940 1230H960',I,3,.5);


{const F='M22 1042Q20 1024 38 1024L300 1020L318 1026L340 1019L650 1022L926 1018Q944 1018 944 1036L940 1236Q940 1250 924 1250L706 1254L690 1247L668 1254L42 1254Q26 1254 26 1238Z';
cs(F,0,-6,'s2',.6);p('M20 1046L30 1262Q32 1276 48 1276L922 1274Q938 1274 938 1258L944 1044Z','#4f2c14',5);p(F,'url(#plk)',5,'','');wood(F,.95,'wd');wood(F,.7,'wf');
l('M36 1028L300 1024L318 1030L340 1023L650 1026L930 1022',"#ffe2ac",4,.75);l('M34 1246L668 1249L690 1243L706 1249L926 1245',"#3a1d0c",5,.45);
[[92,1118,17,9],[880,1148,18,10]].forEach(k=>{for(let q=4;q>0;q--)add(`<ellipse cx="${k[0]}" cy="${k[1]}" rx="${k[2]*q/3}" ry="${k[3]*q/3}" fill="none" stroke="#4a240e" stroke-width="2.600" opacity="${.75-q*.1}"/>`);n(C(k[0],k[1],7,4),'#3a1c0b',.9)});
l('M300 1020l-8 24l12 16l-4 14M668 1254l7 -22l-9 -14',"#2c1508",3.500,.85);
[[56,1054],[910,1050],[58,1226],[906,1222]].forEach(q=>{cs(C(q[0],q[1],12),2,4,'s1',.7);p(C(q[0],q[1],12),'url(#btn)',3.5);l(`M${q[0]-7} ${q[1]+5}L${q[0]+7} ${q[1]-5}`,'#4a4038',3.500)});}
const r=13.2,y=16,O=c=>`M${c-r} ${y}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0`;const W=O(16)+`M${16-r} ${y}V41M44 5V29.200`+O(72)+`M${72-r} ${y}V-9.500M100 5V29.200M100 17C100 8 105 3.600 112 3.800`+O(137)+`M${137+r} 5V29.200M165 5V29.200M179 5V29.200M179 16C179 8 184 3.400 190.500 3.400C197 3.400 202 8 202 16V29.200`;
const T=(dx,dy,c,w,op=1)=>`<path d="${W}" transform="translate(${dx} ${dy})" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" opacity="${op}"/>`,D=(dx,dy,c,q)=>[44,165].map(x=>`<circle cx="${x+dx}" cy="${-7+dy}" r="${q}" fill="${c}"/>`).join('');

// 새긴 글자: 아래오른쪽 밝은 모서리 → 어두운 홈 → 위왼쪽 짙은 안그림자
add(`<g transform="translate(137 1090) scale(3.36)">`+T(1,1.2,'#ffe0a6',11,.95)+D(1,1.2,'#ffe0a6',6.300)+T(0,0,'#2a1206',11)+D(0,0,'#2a1206',6.300)+T(.7,1,'#5e2f13',8.800)+D(.7,1,'#d8451f',5.200)+T(1.500,2,'#7c4320',5.600,.85)+[44,165].map(x=>`<circle cx="${x+1.300}" cy="-5.400" r="3.400" fill="#ff7a4a"/>`).join('')+'</g>');
(async()=>{const b=await chromium.launch();const pg=await b.newPage({viewport:{width:960,height:1280},deviceScaleFactor:2});await pg.setContent(`<style>*{margin:0}body{background:#efe5d0}text{font-family:sans-serif}</style><svg width=960 height=1280 viewBox="0 0 960 1280" style="display:block"><defs><filter id=w x=0 y=0 width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".018" numOctaves=2 seed=7 result=t /><feDisplacementMap in=SourceGraphic in2=t scale=2.800 /></filter><linearGradient id=vol x1=0 y1=0 x2=.75 y2=1><stop offset=0 stop-color="#fff" stop-opacity=".34"/><stop offset=.4 stop-color="#fff" stop-opacity=".04"/><stop offset=1 stop-color="#24130c" stop-opacity=".34"/></linearGradient><linearGradient id=dk x1=0 y1=0 x2=1 y2=1><stop offset=0 stop-color="#2b1a14" stop-opacity=".16"/><stop offset=.6 stop-color="#fff3cf" stop-opacity=".22"/><stop offset=1 stop-color="#2b1a14" stop-opacity=".14"/></linearGradient><linearGradient id=cy x1=0 y1=0 x2=1 y2=0><stop offset=0 stop-color="#000" stop-opacity=".12"/><stop offset=.28 stop-color="#fff" stop-opacity=".4"/><stop offset=.55 stop-color="#000" stop-opacity="0"/><stop offset=1 stop-color="#000" stop-opacity=".34"/></linearGradient>
<linearGradient id=wl x1=0 y1=0 x2=1 y2=1><stop offset=0 stop-color="#d9cbb2"/><stop offset=.6 stop-color="#efe4cd"/><stop offset=1 stop-color="#e2d3b8"/></linearGradient><linearGradient id=sky x1=0 y1=0 x2=0 y2=1><stop offset=0 stop-color="#7fbfe2"/><stop offset=1 stop-color="#def1f3"/></linearGradient><linearGradient id=cam x1=0 y1=0 x2=1 y2=1><stop offset=0 stop-color="#e8ebe0"/><stop offset=1 stop-color="#b9c3bb"/></linearGradient><radialGradient id=lens cx=.38 cy=.32 r=.75><stop offset=0 stop-color="#8fb4d8"/><stop offset=.35 stop-color="#35506e"/><stop offset=1 stop-color="#0a0f16"/></radialGradient><radialGradient id=btn cx=.36 cy=.3 r=.8><stop offset=0 stop-color="#fff"/><stop offset=1 stop-color="#cfc8b8"/></radialGradient>
<linearGradient id=plk x1=0 y1=0 x2=0 y2=1><stop offset=0 stop-color="#efbb7c"/><stop offset=.5 stop-color="#dca05c"/><stop offset=1 stop-color="#bd7b3c"/></linearGradient>
<filter id=s1 x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation=5 /></filter><filter id=s2 x="-50%" y="-80%" width="200%" height="260%"><feGaussianBlur stdDeviation=13 /></filter><filter id=s3 x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation=24 /></filter>
<filter id=wd x=0 y=0 width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".0035 .075" numOctaves=5 seed=11 /><feColorMatrix values="0 0 0 0 .27 0 0 0 0 .13 0 0 0 0 .05 0 2.800 0 0 -1.050"/></filter>
<filter id=wf x=0 y=0 width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".002 .034" numOctaves=4 seed=5 /><feColorMatrix values="0 0 0 0 .24 0 0 0 0 .11 0 0 0 0 .04 0 3.600 0 0 -1.500"/></filter><radialGradient id=vg cx=.52 cy=.42 r=.78><stop offset=.6 stop-color="#1c0f08" stop-opacity="0"/><stop offset=1 stop-color="#1c0f08" stop-opacity=".36"/></radialGradient><filter id=pp x=0 y=0 width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".035 .05" numOctaves=4 seed=3 /><feColorMatrix values="0 0 0 0 .35 0 0 0 0 .25 0 0 0 0 .2 0 0 0 1.500 -.62"/></filter></defs><g filter="url(#w)">${o}</g><rect width=960 height=1280 fill="url(#vg)"/><rect width=960 height=1280 filter="url(#pp)" opacity=".10" style="mix-blend-mode:multiply"/></svg>`);
await pg.screenshot({path:process.argv[2]||'pibrain_boot.png'});await b.close()})()
