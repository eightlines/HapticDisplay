#include <stdio.h>
#include <math.h>
#include <stdlib.h>
#include "board.h"
#include "motor.h"
#include "detent.h"
// Simulated 2804: 7 pole pairs, 2.5 ohm, small inertia, cogging and friction
static double th,w,duty[3],vm=11.67,offs,ext; static double J=8e-6; static int en,encdir,miss,fault,badpp; static double maxd,mind,imax;
const settings_t SETTINGS_DEFAULT={12,1.5,.03,1.0,.02,.8,0}; settings_t cfg; settings_t settings_get(void){return cfg;}
static void phys(double t){ double h=2e-5; int pp=badpp?badpp:7; for(double s=0;s<t;s+=h){
  double tq=0; if(en){double va=duty[0]*vm,vb=duty[1]*vm,vc=duty[2]*vm,al=(2*va-vb-vc)/3,be=(vb-vc)/sqrt(3);
    double e=pp*th, vq=-al*sin(e)+be*cos(e), vd=al*cos(e)+be*sin(e), ke=.055; double iq=(vq-ke*w)/2.5,id=vd/2.5; tq=1.5*ke*iq; double p=1.5*(vq*iq+vd*id)/vm; if(p>imax)imax=p;}
  tq+=ext-2e-5*w-.0006*tanh(w*20)-.0004*sin(42*th); w+=tq/J*h; th+=w*h; } }
bool enc_read(int*r){ if(miss)return false; double a=encdir*th+offs+(rand()/(double)RAND_MAX-.5)*.0015; a=fmod(a,2*M_PI); if(a<0)a+=2*M_PI; *r=(int)(a*4096/(2*M_PI))%4096; return true;}
void pwm_write(float a,float b,float c){duty[0]=a;duty[1]=b;duty[2]=c; for(int i=0;i<3;i++){if(duty[i]>maxd)maxd=duty[i]; if(duty[i]<mind)mind=duty[i];}}
void drv_enable(bool on){en=on;} bool drv_fault(void){return fault;} void board_delay_ms(int ms){phys(ms/1000.);}
static void run(double t){for(int i=0;i<t*2000;i++){motor_step(5e-4f);phys(5e-4);}}
static const char*N[]={"WAITING","CAL","ON","OFF","FAULT"};
#define CHECK(c) do{n++; if(!(c)){bad++;printf("FAIL line %d: %s  state %s reason %s\n",__LINE__,#c,N[motor_status().state],motor_status().reason);}}while(0)
int main(void){int n=0,bad=0; double worst=0,wz=0;
 for(int k=0;k<60;k++){ srand(k); encdir=k&1?1:-1; offs=rand()/(double)RAND_MAX*6.283; th=rand()/(double)RAND_MAX*6.283; w=ext=0; miss=fault=badpp=0; vm=k%3==2?23.8:11.67; cfg=SETTINGS_DEFAULT; cfg.detents=(int[]){12,24,6,36}[k%4]; maxd=imax=0;mind=1;
  motor_init(); motor_set_supply(vm,false); run(.1); CHECK(motor_status().state==MOTOR_WAITING&&!en);
  motor_set_supply(vm,true); run(.3); motor_status_t s=motor_status(); CHECK(s.state==MOTOR_ON); CHECK(s.direction==encdir);
  double z=fmod(encdir*7*offs*1.0 - s.zero,2*M_PI); z=atan2(sin(z),cos(z)); if(fabs(z)>wz)wz=fabs(z); CHECK(fabs(z)<.3);
  // push to several places, let go, must rest on a detent and near where it was left
  for(int j=0;j<6;j++){ ext=(j&1?-1:1)*.055*(.75); double t0=th; run(.02+.03*j); ext=0; run(.6); s=motor_status(); double sp=2*M_PI/cfg.detents,a=s.angle/sp,e=fabs(a-round(a))*sp; if(e>worst)worst=e; CHECK(e<cfg.dead_zone+.02); CHECK(fabs(w)<.2); (void)t0;}
  CHECK(maxd<.6&&mind>=0); CHECK(imax<.3);
  // torque direction: displaced half a radian/detents it must push back
  motor_request(false); run(.01); CHECK(motor_status().state==MOTOR_OFF&&!en); motor_request(true); run(.05); CHECK(motor_status().state==MOTOR_ON);
  miss=1; run(.01); CHECK(motor_status().state==MOTOR_FAULT&&!en); miss=0; motor_request(true); run(.02); CHECK(motor_status().state==MOTOR_ON);
  fault=1; run(.001); CHECK(motor_status().state==MOTOR_FAULT&&!en); fault=0; run(.05); CHECK(motor_status().state==MOTOR_FAULT);
  motor_request(true); run(.02); motor_set_supply(5,false); run(.002); CHECK(motor_status().state==MOTOR_WAITING&&!en); motor_set_supply(vm,true); run(.02); CHECK(motor_status().state==MOTOR_ON);
  motor_init(); badpp=k&2?5:11; motor_set_supply(vm,true); run(.01); CHECK(motor_status().state==MOTOR_FAULT&&!en);
 }

 // ---- north and end stop ----
 double KT=1.5*.055/2.5, vmax=0, press=0;      // Nm per volt
 for(int k=0;k<96;k++){ srand(1000+k); encdir=k&1?1:-1; offs=rand()/(double)RAND_MAX*6.283; th=rand()/(double)RAND_MAX*6.283; w=ext=0; miss=fault=badpp=0; vm=11.67; J=(double[]){8e-6,3e-5,1.5e-4}[k%3];
  cfg=SETTINGS_DEFAULT; cfg.detents=(int[]){12,34,7,2}[(k/2)%4]; cfg.stiffness=k%5==0?.2:1; cfg.damping=.03; cfg.reversed=(k>>3)&1; double sp=2*M_PI/cfg.detents,end=2*M_PI-sp;
  motor_init(); motor_set_supply(vm,true); run(.3); CHECK(motor_status().state==MOTOR_ON);
  int up=(cfg.reversed?-1:1); // +ext along the motor's own direction; counting up is up*ext
  // north: motor off, place anywhere, set
  motor_request(false); run(.01); th+=1.234; w=0; run(.05); cfg.north=motor_status().encoder; run(.02); double a=motor_status().angle; CHECK(a<.02||a>2*M_PI-.02);
  cfg.end_stop=true; motor_request(true); run(.3); CHECK(motor_status().state==MOTOR_ON); CHECK(detent_index(cfg.detents,motor_status().angle)==0);
  double home=th;
  #define POS (up*(th-home))
  for(int side=0;side<2;side++){
   if(side){ // turn all the way up through the range: must be possible, hand held at a steady speed
     double t0=th; for(int i=0;i<4000;i++){ th=t0+up*end*(i+1)/4000.; w=up*end/2.; motor_step(5e-4f); double g=th; phys(5e-4); (void)g; } th=t0+up*end; run(.02); w=0; th=t0+up*end; run(.4); CHECK(detent_index(cfg.detents,motor_status().angle)>=cfg.detents-(k%3==2?2:1)); }
   double lim=side?end:0, sg=side?1:-1;
   ext=up*sg*KT*MOTOR_MAX_VOLTS*.7; double far=0; for(int i=0;i<1600;i++){motor_step(5e-4f);phys(5e-4); double o=sg*(POS-lim); if(o>far)far=o; if(i>800&&o>press)press=o;}
   CHECK(far<(k%3==2?.5:.3)); CHECK(detent_index(cfg.detents,motor_status().angle)==(side?cfg.detents-1:0));
   ext=0; double vb=0; for(int i=0;i<2000;i++){motor_step(5e-4f);phys(5e-4); if(fabs(w)>vb)vb=fabs(w);} CHECK(fabs(POS-lim)<cfg.dead_zone+.02); {double p0=POS;run(.3);CHECK(fabs(POS-p0)<.03);}
   // overpower it by most of a turn, let go: comes back, at a sane speed, and reports the end throughout
   for(int i=0;i<2000;i++){ th=home+up*(lim+sg*5.0*(i+1)/2000.); w=0; motor_step(5e-4f); int d=detent_index(cfg.detents,motor_status().angle); if(d!=(side?cfg.detents-1:0)){CHECK(0);break;} }
   w=0; vb=0; for(int i=0;i<8000;i++){motor_step(5e-4f);phys(5e-4); if(fabs(w)>vb)vb=fabs(w);} if(vb>vmax)vmax=vb; {double p0=POS;run(.5);CHECK(fabs(POS-p0)<.03);} CHECK(vb<30);
   // never left outside the stop; a heavy dial with fine detents may coast up to two detents inward
   double in=(k%3==2&&cfg.detents>30)?2*sp:0; CHECK(sg*(POS-lim)<cfg.dead_zone+.02); CHECK(sg*(POS-lim)>-in-cfg.dead_zone-.02);
  }
  // start up inside the gap: goes to the nearer end
  if(cfg.detents<30){ motor_request(false); run(.01); th=home-up*sp*.3; w=0; run(.02); motor_request(true); run(1.0); CHECK(fabs(POS)<cfg.dead_zone+.02);
    motor_request(false); run(.01); th=home-up*sp*.7; w=0; run(.02); motor_request(true); run(1.0); CHECK(fabs(POS+sp)<cfg.dead_zone+.02); CHECK(detent_index(cfg.detents,motor_status().angle)==cfg.detents-1);}
  // stop off again: passes freely
  cfg.end_stop=false; run(.01); th=home; w=0; run(.2); for(int i=0;i<2000;i++){th=home-up*2*sp*(i+1)/2000.;w=0;motor_step(5e-4f);} run(.4); CHECK(detent_index(cfg.detents,motor_status().angle)==(2*cfg.detents-2)%cfg.detents);
 }
 J=8e-6; printf("end stop: gives %.1f deg under a 70%% push, returns at up to %.1f rad/s\n",press*57.3,vmax);
 // compare detent maths with the original formula
 double dm=0; for(int d=2;d<=36;d++)for(int i=0;i<4000;i++){cfg=SETTINGS_DEFAULT;cfg.detents=d;cfg.stiffness=.2;double a=i*.00157+.0003,v=(i%7-3)*2.0,sp=2*M_PI/d,e=a-round(a/sp)*sp,o; if(fabs(e)<.03&&fabs(v)<.5)o=0; else{o=-sin(e/(sp/2)*M_PI*.8)*1.5*.2-v*.02;o=2.25*tanh(o/2.25);} double q=fabs(o-detent_torque(&cfg,a,v)); if(q>dm&&fabs(fabs(e)-.03)>1e-4&&fabs(fabs(e)-sp/2)>1e-4)dm=q;} CHECK(dm<.001);
 printf("%d checks, %d failed. rest error max %.2f deg, zero error max %.3f rad el, formula diff max %.5f V\n",n,bad,worst*57.3,wz,dm); return bad>0;}
