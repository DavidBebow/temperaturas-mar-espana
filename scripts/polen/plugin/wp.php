<?php
// WordPress simulado: php wp.php <accion> <cg_polen> <hoja> [caida]
error_reporting(E_ALL); set_error_handler(function($n,$m,$f,$l){fwrite(STDERR,"AVISO $m $f:$l\n");return true;});
define('ABSPATH','/'); list(,$acc,$q,$hoja)=array_pad($argv,4,''); $caida=in_array('caida',$argv); $pub=!in_array('borrador',$argv);
$OPT=array('cgpol_pagina'=>7,'cgpol_v'=>'1.0.0');$F=array();$WPE=1;
function register_activation_hook(){} function register_deactivation_hook(){} function add_action($h,$f,$p=10,$n=1){global $F;$F[$h][]=$f;} function add_filter($h,$f,$p=10,$n=1){global $F;$F[$h][]=$f;} function remove_filter(){}
function add_rewrite_rule($a,$b){global $RR;$RR[]=array($a,$b);} function flush_rewrite_rules(){}
function get_option($k,$d=false){global $OPT;return $OPT[$k]??$d;} function update_option($k,$v){global $OPT;$OPT[$k]=$v;} function get_transient($k){return false;} function set_transient(){}
function wp_remote_get($u){global $caida;if($caida)return 'err';if(getenv('VIEJO')&&strpos($u,'github.io')&&(strpos($u,'tipos.json')||strpos($u,'/tipo/')))return array('b'=>'{"generado":"x","ultimo":{}}','c'=>200);$u=str_replace('https://raw.githubusercontent.com/DavidBebow/temperaturas-mar-espana/main/docs/polen/','https://davidbebow.github.io/temperaturas-mar-espana/polen/',$u);if(getenv('VIEJO')==='2'&&(strpos($u,'tipos.json')||strpos($u,'/tipo/')))return array('b'=>'','c'=>404);$p='/home/claude/repo/docs/polen/'.substr($u,strlen('https://davidbebow.github.io/temperaturas-mar-espana/polen/'));return file_exists($p)?array('b'=>file_get_contents($p),'c'=>200):array('b'=>'','c'=>404);}
function is_wp_error($x){return $x==='err';} function wp_remote_retrieve_response_code($r){return $r['c'];} function wp_remote_retrieve_body($r){return $r['b'];}
function did_action($a){return 1;} function doing_action($a){return false;} function get_query_var($k){global $q,$hoja;return $k==='cg_polen'?$q:($k==='cg_polen_h'?$hoja:'');}
function is_page(){return true;} function is_singular(){return true;} function in_the_loop(){return true;} function is_main_query(){return true;} function is_admin(){return false;} function get_the_ID(){return 7;} $n404=false; function is_404(){global $n404;return $n404;}
function get_post_status(){global $pub;return $pub?'publish':'draft';} function home_url($p=''){return 'https://calentamientoglobal.es'.$p;} function esc_url($u){return htmlspecialchars($u);} function esc_attr($u){return htmlspecialchars($u,ENT_QUOTES);} function esc_html($u){return htmlspecialchars($u);}
function wp_date($f){$d=new DateTime(getenv('HOY')?:'now',new DateTimeZone('Europe/Madrid'));return $d->format($f);} function wp_json_encode($x,$f=0){return json_encode($x,$f);} function wp_strip_all_tags($x){return strip_tags($x);} function untrailingslashit($x){return rtrim($x,'/');}
function wp_parse_url($u,$c){return parse_url($u,$c);} function remove_accents($x){return strtr($x,array('Á'=>'A','á'=>'a','é'=>'e','í'=>'i','ó'=>'o','ú'=>'u'));} function wp_unslash($x){return $x;} function status_header($c){echo "[HTTP $c]";} function nocache_headers(){}
class Q{function set_404(){global $n404;$n404=true;}} $wp_query=new Q;
require '/home/claude/pl/cg-polen/cg-polen.php';
function run($h,...$a){global $F;foreach($F[$h]??array() as $f)$a[0]=$f(...$a);return $a[0]??null;}
if($acc==='reglas'){foreach($F['init'] as $f)$f();foreach($RR as $r)echo "$r[0] => $r[1]\n";exit;}
if($acc==='sitemap'){$_SERVER['REQUEST_URI']='/sitemap-polen.xml?x';$F['parse_request'][0]();exit;}
if($acc==='embed'){$_GET['embed']='1';$F['template_redirect'][0]();exit;}
if($acc==='seo'){$F['template_redirect'][0]();echo is_404()?'404':'ok',"\t",$t=run('rank_math/frontend/title','x'),"\t",mb_strlen($t),"\t",$d=run('rank_math/frontend/description','x'),"\t",mb_strlen($d),"\t",run('rank_math/frontend/canonical','x'),"\t",json_encode(run('rank_math/frontend/robots',array('index'=>'index','follow'=>'follow'))),"\n";exit;}
ob_start();$c=run('the_content','ORIGINAL');foreach($F['wp_head'] as $f)$f();foreach($F['wp_footer'] as $f)$f();$j=ob_get_clean();
preg_match_all('#<script type="application/ld\+json">(.*?)</script>#s',$j,$m);foreach($m[1] as $x)if(!json_decode($x))fwrite(STDERR,"JSONLD roto\n");
echo '<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><body style="margin:0">'.$c.$j;
