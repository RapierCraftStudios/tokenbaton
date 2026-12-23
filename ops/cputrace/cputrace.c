// cputrace SECONDS: listens to the kernel's process events (fork/exec/exit) and per-task exit accounting (taskstats).
// Read-only: it subscribes to two netlink feeds and prints lines. Needs root (CAP_NET_ADMIN).
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <time.h>
#include <errno.h>
#include <sys/socket.h>
#include <linux/netlink.h>
#include <linux/connector.h>
#include <linux/cn_proc.h>
#include <linux/genetlink.h>
#include <linux/taskstats.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_REALTIME,&t);return t.tv_sec+t.tv_nsec/1e9;}
static int nl(int proto){int s=socket(PF_NETLINK,SOCK_RAW|SOCK_CLOEXEC,proto);struct sockaddr_nl a={.nl_family=AF_NETLINK};
 if(proto==NETLINK_CONNECTOR)a.nl_groups=CN_IDX_PROC;
 int b=32<<20;setsockopt(s,SOL_SOCKET,SO_RCVBUFFORCE,&b,sizeof b);if(s<0||bind(s,(void*)&a,sizeof a)){perror("netlink");exit(1);}return s;}
static int rd(const char*p,char*b,int n){int f=open(p,O_RDONLY|O_CLOEXEC);if(f<0)return -1;int k=read(f,b,n-1);close(f);if(k<0)k=0;b[k]=0;return k;}
static void clean(char*b,int k){while(k>0&&(b[k-1]==0||b[k-1]=='\n'))k--;for(int i=0;i<k;i++)if((unsigned char)b[i]<32)b[i]=' ';b[k]=0;}
static int family(int s){struct{struct nlmsghdr n;struct genlmsghdr g;char b[256];}m={0};
 m.n.nlmsg_type=GENL_ID_CTRL;m.n.nlmsg_flags=NLM_F_REQUEST;m.g.cmd=CTRL_CMD_GETFAMILY;m.g.version=1;
 struct nlattr*a=(void*)m.b;a->nla_type=CTRL_ATTR_FAMILY_NAME;a->nla_len=NLA_HDRLEN+sizeof TASKSTATS_GENL_NAME;strcpy((char*)a+NLA_HDRLEN,TASKSTATS_GENL_NAME);
 m.n.nlmsg_len=NLMSG_LENGTH(GENL_HDRLEN)+NLA_ALIGN(a->nla_len);send(s,&m,m.n.nlmsg_len,0);
 char r[4096];int k=recv(s,r,sizeof r,0);struct nlmsghdr*h=(void*)r;if(k<=0||h->nlmsg_type==NLMSG_ERROR)return -1;
 int left=h->nlmsg_len-NLMSG_LENGTH(GENL_HDRLEN);a=(void*)((char*)NLMSG_DATA(h)+GENL_HDRLEN);
 while(left>=NLA_HDRLEN&&a->nla_len){if(a->nla_type==CTRL_ATTR_FAMILY_ID)return *(unsigned short*)((char*)a+NLA_HDRLEN);left-=NLA_ALIGN(a->nla_len);a=(void*)((char*)a+NLA_ALIGN(a->nla_len));}
 return -1;}
int main(int c,char**v){double end=now()+atof(v[1]);static char buf[1<<17],p[64],b[2000];setvbuf(stdout,0,_IOFBF,1<<16);
 int cn=nl(NETLINK_CONNECTOR),ts=nl(NETLINK_GENERIC),fam=family(ts);if(fam<0){fprintf(stderr,"no taskstats\n");return 1;}
 {struct{struct nlmsghdr n;struct genlmsghdr g;char b[64];}m={0};m.n.nlmsg_type=fam;m.n.nlmsg_flags=NLM_F_REQUEST;m.g.cmd=TASKSTATS_CMD_GET;m.g.version=1;
  char mask[32];snprintf(mask,32,"0-%ld",sysconf(_SC_NPROCESSORS_ONLN)-1);struct nlattr*a=(void*)m.b;a->nla_type=TASKSTATS_CMD_ATTR_REGISTER_CPUMASK;a->nla_len=NLA_HDRLEN+strlen(mask)+1;strcpy((char*)a+NLA_HDRLEN,mask);
  m.n.nlmsg_len=NLMSG_LENGTH(GENL_HDRLEN)+NLA_ALIGN(a->nla_len);send(ts,&m,m.n.nlmsg_len,0);}
 {char q[NLMSG_SPACE(sizeof(struct cn_msg)+4)]={0};struct nlmsghdr*h=(void*)q;h->nlmsg_len=NLMSG_LENGTH(sizeof(struct cn_msg)+4);h->nlmsg_type=NLMSG_DONE;h->nlmsg_pid=getpid();
  struct cn_msg*m=NLMSG_DATA(h);m->id.idx=CN_IDX_PROC;m->id.val=CN_VAL_PROC;m->len=4;*(int*)m->data=PROC_CN_MCAST_LISTEN;send(cn,q,h->nlmsg_len,0);}
 printf("T %.3f\n",now());struct pollfd f[2]={{cn,POLLIN},{ts,POLLIN}};
 while(now()<end){if(poll(f,2,500)<=0){fflush(stdout);continue;}
  if(f[0].revents){int k=recv(cn,buf,sizeof buf,0);if(k<0){if(errno==ENOBUFS)printf("LOST cn\n");}
   else for(struct nlmsghdr*h=(void*)buf;NLMSG_OK(h,k);h=NLMSG_NEXT(h,k)){struct proc_event*e=(void*)((struct cn_msg*)NLMSG_DATA(h))->data;
    if(e->what==PROC_EVENT_FORK){if(e->event_data.fork.child_pid==e->event_data.fork.child_tgid)printf("F %d %d\n",e->event_data.fork.parent_tgid,e->event_data.fork.child_tgid);}
    else if(e->what==PROC_EVENT_EXEC){int d=e->event_data.exec.process_tgid,n;snprintf(p,64,"/proc/%d/cgroup",d);char g[400]="?";if((n=rd(p,g,400))>0)clean(g,n);else strcpy(g,"?");
     for(char*q=g;*q;q++)if(*q==' ')*q='_';
     snprintf(p,64,"/proc/%d/cmdline",d);n=rd(p,b,sizeof b);if(n>0)clean(b,n);else strcpy(b,"?");printf("E %.3f %d %s %s\n",now(),d,g,b);}}}
  if(f[1].revents){int k=recv(ts,buf,sizeof buf,0);if(k<0){if(errno==ENOBUFS)printf("LOST ts\n");}
   else for(struct nlmsghdr*h=(void*)buf;NLMSG_OK(h,k);h=NLMSG_NEXT(h,k)){if(h->nlmsg_type!=fam)continue;
    int left=h->nlmsg_len-NLMSG_LENGTH(GENL_HDRLEN);struct nlattr*a=(void*)((char*)NLMSG_DATA(h)+GENL_HDRLEN);
    while(left>=NLA_HDRLEN&&a->nla_len){if(a->nla_type==TASKSTATS_TYPE_AGGR_PID){struct nlattr*i=(void*)((char*)a+NLA_HDRLEN);int l=a->nla_len-NLA_HDRLEN;
      while(l>=NLA_HDRLEN&&i->nla_len){if(i->nla_type==TASKSTATS_TYPE_STATS){struct taskstats t;memset(&t,0,sizeof t);int z=i->nla_len-NLA_HDRLEN;memcpy(&t,(char*)i+NLA_HDRLEN,z<(int)sizeof t?z:(int)sizeof t);
        printf("X %u %u %u %llu %s\n",t.ac_tgid,t.ac_pid,t.ac_ppid,(unsigned long long)(t.ac_utime+t.ac_stime),t.ac_comm);}
       l-=NLA_ALIGN(i->nla_len);i=(void*)((char*)i+NLA_ALIGN(i->nla_len));}}
     left-=NLA_ALIGN(a->nla_len);a=(void*)((char*)a+NLA_ALIGN(a->nla_len));}}}}
 printf("T %.3f\n",now());return 0;}
