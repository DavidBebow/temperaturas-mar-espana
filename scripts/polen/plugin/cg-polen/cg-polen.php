<?php
/**
 * Plugin Name: CG · Polen
 * Description: Polen en España: hub /polen/, página de ciudad, una por captador y una por tipo. Datos vivos de GitHub Pages pintados en el servidor.
 * Version: 1.1.0
 * Author: calentamientoglobal.es
 *
 * Cómo se publica: al activarlo crea la página «Polen en España hoy» (slug «polen») EN BORRADOR. Mientras sea
 * borrador, solo ven estas páginas quienes pueden editarla. Al publicar esa página se abren todas, con su sitemap.
 */
if ( ! defined( 'ABSPATH' ) ) { exit; }

final class CG_Polen {
	const V    = '1.1.0';
	const BASE = 'https://davidbebow.github.io/temperaturas-mar-espana/polen/';
	/** Segunda vía: el mismo fichero en el repositorio, por si Pages va con retraso. */
	const RAW  = 'https://raw.githubusercontent.com/DavidBebow/temperaturas-mar-espana/main/docs/polen/';
	const TTL  = 1800;
	const MES  = array( 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre' );
	const DIA  = array( 'domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado' );
	const COL  = array( 'sin polen' => '#c9c9cf', 'bajo' => '#1a8749', 'moderado' => '#f2b705', 'alto' => '#cb181d', '' => '#c9c9cf' );
	const TXT  = array( 'sin polen' => '#1d1d1f', 'bajo' => '#fff', 'moderado' => '#1d1d1f', 'alto' => '#fff', '' => '#1d1d1f' );
	const CIUDAD = array( 'ALER', 'AYTM', 'FACF' );
	/** Provincia del mapa => ciudad. Un dato de hace más de VIEJO días no se pinta como si fuera de ahora. */
	const MEDIDAS = array( 'madrid' => 'madrid', 'avila' => 'avila', 'burgos' => 'burgos', 'leon' => 'leon', 'palencia' => 'palencia', 'salamanca' => 'salamanca', 'segovia' => 'segovia', 'soria' => 'soria', 'valladolid' => 'valladolid', 'zamora' => 'zamora', 'alava' => 'vitoria', 'guipuzcoa' => 'san_sebastian', 'bizkaia' => 'bilbao', 'zaragoza' => 'zaragoza' );
	const VIEJO = 21;

	private static $tipos = null;
	private static $cache = array();
	private static $faq   = array();

	public static function init() {
		register_activation_hook( __FILE__, array( __CLASS__, 'activar' ) );
		register_deactivation_hook( __FILE__, 'flush_rewrite_rules' );
		add_action( 'init', array( __CLASS__, 'reglas' ) );
		add_filter( 'query_vars', array( __CLASS__, 'vars' ) );
		add_action( 'parse_request', array( __CLASS__, 'sitemap' ), 1 );
		add_action( 'wp', array( __CLASS__, 'preparar' ) );
		add_action( 'template_redirect', array( __CLASS__, 'puerta' ), 0 );
		add_filter( 'redirect_canonical', array( __CLASS__, 'sin_redireccion' ) );
		add_filter( 'the_content', array( __CLASS__, 'contenido' ), 5 );
		add_filter( 'pre_get_document_title', array( __CLASS__, 'titulo' ), 30 );
		add_filter( 'rank_math/frontend/title', array( __CLASS__, 'titulo' ), 30 );
		add_filter( 'rank_math/frontend/description', array( __CLASS__, 'descripcion' ), 30 );
		add_filter( 'rank_math/frontend/canonical', array( __CLASS__, 'canonica' ), 30 );
		add_filter( 'rank_math/opengraph/url', array( __CLASS__, 'canonica' ), 30 );
		add_filter( 'rank_math/frontend/robots', array( __CLASS__, 'robots_meta' ), 30 );
		add_filter( 'rank_math/sitemap/entry', array( __CLASS__, 'fuera_de_rankmath' ), 30, 3 );
		add_filter( 'robots_txt', array( __CLASS__, 'robots_txt' ), 99, 2 );
		add_action( 'wp_head', array( __CLASS__, 'jsonld' ), 99 );
		add_action( 'wp_footer', array( __CLASS__, 'js' ), 99 );
	}

	/* ------------------------------------------------------------ Página y rutas */

	public static function activar() {
		if ( ! get_post( (int) get_option( 'cgpol_pagina' ) ) ) {
			$p  = get_page_by_path( 'polen' );
			$id = $p ? $p->ID : wp_insert_post( array(
				'post_type' => 'page', 'post_status' => 'draft', 'post_name' => 'polen', 'post_title' => 'Polen en España hoy',
				'post_content' => '<!-- wp:paragraph --><p>Esta página la pinta el plugin «CG · Polen».</p><!-- /wp:paragraph -->',
				'comment_status' => 'closed', 'ping_status' => 'closed',
			) );
			if ( $id && ! is_wp_error( $id ) ) {
				update_post_meta( $id, '_wp_page_template', 'page-templates/no-wrapper.php' );
				update_option( 'cgpol_pagina', $id, true );
			}
		}
		self::reglas();
		flush_rewrite_rules();
		update_option( 'cgpol_v', self::V, true );
	}

	private static function pagina() { return (int) get_option( 'cgpol_pagina' ); }
	private static function publica() { return self::pagina() && 'publish' === get_post_status( self::pagina() ); }

	public static function reglas() {
		$id = self::pagina();
		if ( ! $id ) { return; }
		add_rewrite_rule( '^polen/?$', 'index.php?page_id=' . $id . '&cg_polen=hub', 'top' );
		add_rewrite_rule( '^polen/madrid/?$', 'index.php?page_id=' . $id . '&cg_polen=ciudad', 'top' );
		add_rewrite_rule( '^polen/([a-z-]+)/?$', 'index.php?page_id=' . $id . '&cg_polen=lugar&cg_polen_h=$matches[1]', 'top' );
		add_rewrite_rule( '^polen/madrid/([a-z-]+)/?$', 'index.php?page_id=' . $id . '&cg_polen=hoja&cg_polen_h=$matches[1]', 'top' );
		if ( get_option( 'cgpol_v' ) !== self::V ) {
			update_option( 'cgpol_v', self::V, true );
			flush_rewrite_rules();
		}
	}

	public static function vars( $v ) { return array_merge( $v, array( 'cg_polen', 'cg_polen_h' ) ); }

	/** array( clase, clave ): hub | ciudad | tipo,<k> | captador,<slug> | null si no es nuestra; '404' si no existe. */
	private static function ruta() {
		static $r = false;
		if ( false !== $r ) { return $r; }
		if ( ! did_action( 'wp' ) && ! doing_action( 'wp' ) ) { return null; }
		$q = (string) get_query_var( 'cg_polen' );
		if ( ! $q && self::pagina() && is_page( self::pagina() ) ) { $q = 'hub'; }
		if ( ! $q ) { return $r = null; }
		if ( 'lugar' === $q ) {
			$h = (string) get_query_var( 'cg_polen_h' );
			if ( 'madrid' !== $h && in_array( str_replace( '-', '_', $h ), self::MEDIDAS, true ) ) { return $r = array( 'lugar', $h ); }
			return $r = array( '404', $h );
		}
		if ( 'hoja' !== $q ) { return $r = array( 'ciudad' === $q ? 'ciudad' : 'hub', '' ); }
		$h = (string) get_query_var( 'cg_polen_h' );
		foreach ( self::tipos() as $k => $t ) { if ( $t['slug'] === $h ) { return $r = array( 'tipo', $k ); } }
		$m = self::dato( 'madrid.json' );
		foreach ( $m ? $m['captadores'] : array() as $c ) { if ( self::slug_cap( $c ) === $h ) { return $r = array( 'captador', $c['slug'] ); } }
		return $r = array( '404', $h );
	}

	public static function preparar() {
		if ( is_admin() || ! self::ruta() ) { return; }
		remove_filter( 'the_content', 'wpautop' );
		remove_filter( 'the_content', 'wptexturize' );
	}

	public static function puerta() {
		$r = self::ruta();
		if ( ! $r ) { return; }
		if ( '404' === $r[0] && ! is_404() ) {
			global $wp_query;
			$wp_query->set_404(); status_header( 404 ); nocache_headers();
			return;
		}
		if ( isset( $_GET['embed'] ) && ! is_404() && in_array( $r[0], array( 'ciudad', 'tipo', 'captador', 'lugar' ), true ) ) { self::incrustado( $r ); }
	}

	public static function sin_redireccion( $u ) { return get_query_var( 'cg_polen' ) ? false : $u; }

	/* ------------------------------------------------------------ Datos */

	/** JSON de Pages con caché de 30 minutos y copia de la última lectura buena. */
	private static function dato( $f ) {
		if ( array_key_exists( $f, self::$cache ) ) { return self::$cache[ $f ]; }
		$k = 'cgpol_' . md5( $f );
		$d = get_transient( $k );
		if ( ! self::vale( $f, $d ) ) {
			$d = null;
			foreach ( array( self::BASE, self::RAW ) as $b ) {
				$r = wp_remote_get( $b . $f, array( 'timeout' => 6 ) );
				$x = ( ! is_wp_error( $r ) && 200 === (int) wp_remote_retrieve_response_code( $r ) ) ? json_decode( wp_remote_retrieve_body( $r ), true ) : null;
				if ( self::vale( $f, $x ) ) { $d = $x; break; }
			}
			if ( $d ) {
				set_transient( $k, $d, self::TTL );
				update_option( $k . '_ok', $d, false );
			} else {
				$d = get_option( $k . '_ok' );
				$d = self::vale( $f, $d ) ? $d : null;
				if ( $d ) { set_transient( $k, $d, 300 ); }
			}
		}
		return self::$cache[ $f ] = $d;
	}

	/** ¿Está entero? Un fichero antiguo o a medias no se usa. */
	private static function vale( $f, $d ) {
		if ( ! is_array( $d ) || empty( $d['generado'] ) ) { return false; }
		if ( 'index.json' === $f && empty( $d['ciudades']['madrid']['slug'] ) ) { return false; }
		if ( 0 === strpos( $f, 'ciudad/' ) && ! ( 'granos' === ( $d['clase'] ?? '' ) ? isset( $d['graficos'] ) : isset( $d['empatan'], $d['semanas'] ) ) ) { return false; }
		$q = 'index.json' === $f ? array( 'escala', 'ciudades' ) : ( 'tipos.json' === $f ? array( 'tipos' ) : ( 'madrid.json' === $f ? array( 'tipos', 'captadores', 'fecha_dato' ) : ( 0 === strpos( $f, 'madrid/tipo/' ) ? array( 'ultimo', 'serie', 'calendario', 'meses_fuertes', 'completas', 'costumbre_dia_del_anio' ) : ( 0 === strpos( $f, 'madrid/captador/' ) ? array( 'tipos', 'fecha_dato', 'nombre' ) : ( 0 === strpos( $f, 'ciudad/' ) ? array( 'tipos', 'fecha_dato', 'clase', 'fuente' ) : array( 'tipos' ) ) ) ) ) );
		foreach ( $q as $c ) { if ( empty( $d[ $c ] ) ) { return false; } }
		return true;
	}

	private static function tipos() {
		if ( null === self::$tipos ) { self::$tipos = include __DIR__ . '/inc/tipos.php'; }
		return self::$tipos;
	}

	private static function escala() { $i = self::dato( 'index.json' ); return $i ? $i['escala']['tipos'] : array(); }
	private static function con_escala( $k ) { $e = self::escala(); return ! empty( $e[ $k ]['alto_por_encima_de'] ); }
	private static function slug_cap( $c ) { return str_replace( 'madrid-', '', is_array( $c ) ? $c['slug'] : $c ); }
	private static function nom_cap( $n ) { return str_replace( 'Madrid, ', '', $n ); }
	/** «Getafe», «el Barrio de Salamanca», «la Ciudad Universitaria». */
	private static function en_cap( $n ) { $n = self::nom_cap( $n ); return ( 0 === strpos( $n, 'Barrio' ) ? 'el ' : ( 0 === strpos( $n, 'Ciudad' ) ? 'la ' : '' ) ) . $n; }
	private static function por_tipo( $l ) { $o = array(); foreach ( $l as $z ) { $o[ $z['tipo'] ] = $z; } return $o; }

	/* ------------------------------------------------------------ Textos */

	private static function n( $v, $d = 0 ) {
		$s = number_format( (float) $v, $d, ',', '.' );
		return $d ? preg_replace( '/,0+$/', '', $s ) : $s;
	}
	private static function fe( $s, $a = false ) {
		$p = explode( '-', substr( $s, 0, 10 ) );
		return (int) $p[2] . ' de ' . self::MES[ $p[1] - 1 ] . ( $a ? ' de ' . $p[0] : '' );
	}
	private static function fc( $s ) { $p = explode( '-', $s ); return (int) $p[2] . ' ' . substr( self::MES[ $p[1] - 1 ], 0, 3 ); }
	private static function granos( $v ) { return self::n( $v, 1 ) . ( 1.0 === (float) $v ? ' grano' : ' granos' ); }
	private static function may( $s ) { return mb_strtoupper( mb_substr( $s, 0, 1 ) ) . mb_substr( $s, 1 ); }
	private static function lista( $a ) { $u = array_pop( $a ); return $a ? implode( ', ', $a ) . ' y ' . $u : (string) $u; }
	/** Nombres de plantas: muchos llevan ya un «y» dentro. */
	private static function nombres( $K ) {
		$T = self::tipos(); $a = array(); foreach ( $K as $k ) { $a[] = $T[ $k ]['n']; }
		return count( $a ) > 1 && strpos( implode( '', $a ), ' y ' ) ? preg_replace( '/, ([^,]+)$/', ', y de $1', implode( ', ', $a ) ) : self::lista( $a );
	}
	private static function u( $r = '' ) { return home_url( '/polen/' . $r ); }
	private static function ni( $x, $t = '' ) {
		$x = (string) $x;
		return '<span class="cgem-ni" style="background:' . self::COL[ $x ] . ';color:' . self::TXT[ $x ] . '">' . ( $t ? $t : ( $x ? self::may( $x ) : 'Sin escala' ) ) . '</span>';
	}
	private static function meses( $m ) { return self::lista( array_map( function ( $i ) { return self::MES[ $i - 1 ]; }, $m ) ); }

	/* ------------------------------------------------------------ Piezas */

	private static function sec( $i, $t, $s = '' ) { return '<h2 class="cgem-sec" id="' . $i . '">' . $t . '</h2>' . ( $s ? '<p class="cgem-sub">' . $s . '</p>' : '' ); }

	private static function cab( $fecha, $h1, $sp, $frase, $nav, $mig = array() ) {
		$o = '<header class="cgem-cab">';
		if ( $mig ) {
			$m = array();
			foreach ( $mig as $t => $u ) { $m[] = $u ? '<a href="' . esc_url( $u ) . '">' . $t . '</a>' : $t; }
			$o .= '<nav class="cgem-mig" aria-label="Estás en">' . implode( ' › ', $m ) . '</nav>';
		}
		$o .= '<div class="cgem-vivo"><span' . ( time() - strtotime( $fecha ) > self::VIEJO * 86400 ? ' style="background:#9a9aa3;animation:none;box-shadow:none"' : '' ) . '></span>Última medición: ' . self::fe( $fecha, true ) . '</div><h1 class="cgem-h1 n" style="max-width:20ch"><span>' . $sp . '</span>' . $h1 . '</h1><p class="cgem-entr">' . $frase . '</p><nav class="cgem-nav" aria-label="En esta página">';
		foreach ( $nav as $a => $t ) { $o .= '<a href="#' . $a . '">' . $t . '</a>'; }
		return $o . '</nav></header>';
	}

	private static function barra( $niv ) {
		$o = '<div class="cgem-pv" style="grid-template-columns:repeat(3,minmax(0,1fr))">';
		foreach ( array( 'bajo', 'moderado', 'alto' ) as $l ) {
			$s = $l === $niv;
			$o .= '<div style="background:' . ( $s ? self::COL[ $l ] : '#3a3a3f' ) . ';color:' . ( $s ? self::TXT[ $l ] : '#d2d2d7' ) . ';padding:12px 6px"><b>' . self::may( $l ) . '</b></div>';
		}
		return $o . '</div>';
	}

	/** Previsión de Madrid para un tipo, o null si hoy no hay. Nunca enseña días ya pasados. */
	private static function prev( $k ) {
		$p = self::dato( 'prevision/madrid.json' );
		$z = $p && isset( $p['tipos'][ $k ] ) ? $p['tipos'][ $k ] : null;
		if ( ! $z || 'ok' !== $z['estado'] || empty( $z['dias'] ) ) { return null; }
		$hoy = wp_date( 'Y-m-d' );
		$z['dias'] = array_values( array_filter( $z['dias'], function ( $d ) use ( $hoy ) { return $d['dia'] >= $hoy; } ) );
		return $z['dias'] ? $z : null;
	}
	private static function prev_html( $z ) {
		$o = '<div class="cgem-pv" style="grid-template-columns:repeat(' . min( 4, count( $z['dias'] ) ) . ',minmax(0,1fr))">';
		foreach ( $z['dias'] as $d ) {
			$t  = strtotime( $d['dia'] . ' 12:00:00 UTC' );
			$o .= '<div><b>' . self::may( self::DIA[ (int) gmdate( 'w', $t ) ] ) . ' ' . (int) gmdate( 'j', $t ) . '</b>' . self::ni( $d['nivel'] ) . '</div>';
		}
		return preg_replace( '/ style="[^"]*"/', count( $z['dias'] ) < 4 ? '$0' : '', $o, 1 ) . '</div>';
	}
	private static function acierto( $z ) {
		$a = isset( $z['dias'][1] ) ? $z['dias'][1] : $z['dias'][0];
		return 'Experimental. En 2024, 2025 y 2026 avisó de ' . $a['detecta'][0] . ' de cada 100 días de nivel alto, y se cumplieron ' . $a['acierta'][0] . ' de cada 100 avisos. El margen es ancho: entre ' . $a['detecta'][1] . ' y ' . $a['detecta'][2] . ' días avisados.';
	}
	/** Tipos con previsión hoy, el de nivel más alto primero. */
	private static function prevs() {
		$o = array(); $r = array( 'bajo' => 1, 'moderado' => 2, 'alto' => 3 );
		foreach ( array( 'gramineas', 'platano', 'cipres' ) as $k ) { $z = self::prev( $k ); if ( $z ) { $o[ $k ] = $z; } }
		uasort( $o, function ( $a, $b ) use ( $r ) { return max( array_map( function ( $d ) use ( $r ) { return $r[ $d['nivel'] ]; }, $b['dias'] ) ) - max( array_map( function ( $d ) use ( $r ) { return $r[ $d['nivel'] ]; }, $a['dias'] ) ); } );
		return $o;
	}
	private static function azul( $pie = '' ) {
		$P = self::prevs(); $T = self::tipos(); $o = '';
		foreach ( $P as $k => $z ) { $o .= '<p class="cgem-t">Previsión de ' . $T[ $k ]['n'] . ' en Madrid</p>' . self::prev_html( $z ); }
		if ( ! $o ) {
			$o = '<p class="cgem-t">Previsión</p><p class="cgem-l">Ahora no hay previsión</p><p class="cgem-d">La damos en la temporada de ciprés (de mediados de diciembre a mediados de abril), plátano de sombra (marzo y abril) y gramíneas (de mediados de marzo a julio), y solo si hay una medición reciente.</p>';
		}
		return $o . '<p class="cgem-d cgem-pie">' . ( $P ? ( $pie ? $pie : self::acierto( reset( $P ) ) ) : 'Mientras tanto, mira el calendario de cada tipo.' ) . '</p>';
	}

	private static function tira( $cal, $esc ) {
		$c = $esc ? array( '#e4e4e9', '#a9d9bd', '#f2b705', '#cb181d' ) : array( '#e4e4e9', '#a9c9ea', '#0058b0' );
		$t = $esc ? array( 'casi nada', 'bajo', 'moderado', 'alto' ) : array( 'casi nada', 'algo', 'su época fuerte' );
		$o = '<div class="cgem-mm" role="img" aria-label="Calendario en Madrid: ' . implode( ', ', array_map( function ( $i, $x ) use ( $t ) { return self::MES[ $i ] . ' ' . $t[ $x ]; }, array_keys( $cal ), $cal ) ) . '">';
		foreach ( $cal as $i => $x ) { $o .= '<span aria-hidden="true"><i style="background:' . $c[ $x ] . '"></i>' . mb_strtoupper( mb_substr( self::MES[ $i ], 0, 1 ) ) . '</span>'; }
		return $o . '</div>';
	}
	const LEY = '<div class="cgem-ley" style="color:#3a3a3f"><span><i style="background:#e4e4e9;height:12px"></i>Casi nada</span><span><i style="background:#a9d9bd;height:12px"></i>Bajo</span><span><i style="background:#f2b705;height:12px"></i>Moderado</span><span><i style="background:#cb181d;height:12px"></i>Alto</span></div>';

	private static function calendario() {
		$F = self::dato( 'tipos.json' ); $T = self::tipos(); $c = array( '#e4e4e9', '#a9d9bd', '#f2b705', '#cb181d' ); $f = '';
		foreach ( $F ? $F['tipos'] : array() as $k => $z ) {
			if ( ! self::con_escala( $k ) ) { continue; }
			$f .= '<tr><th scope="row"><a href="' . self::u( 'madrid/' . $T[ $k ]['slug'] . '/' ) . '" style="color:inherit;text-decoration:none">' . $z['nombre'] . '</a></th>';
			foreach ( $z['calendario'] as $i => $x ) { $f .= '<td><i style="background:' . $c[ $x ] . '" title="' . self::MES[ $i ] . '"></i></td>'; }
			$f .= '</tr>';
		}
		return '<div class="cgem-c s12"><table class="cgem-cal"><thead><tr><th></th><th>' . implode( '</th><th>', str_split( 'EFMAMJJASOND' ) ) . '</th></tr></thead><tbody>' . $f . '</tbody></table>' . self::LEY . '</div>';
	}

	private static function fila_dl( $a ) { $o = ''; foreach ( $a as $t => $d ) { if ( '' !== (string) $d ) { $o .= '<dt>' . $t . '</dt><dd>' . $d . '</dd>'; } } return '<dl>' . $o . '</dl>'; }

	private static function frase_anio( $k, $u, $corta = false ) {
		if ( empty( $u['temporada'] ) ) { return ''; }
		if ( isset( $u['dias_alto_mediana'] ) && ( $u['dias_alto'] > 0 || $u['dias_alto_mediana'] >= 1 ) ) {
			return $u['dias_alto'] . ( 1 === $u['dias_alto'] ? ' día' : ' días' ) . ' de nivel alto en Madrid' . ( $corta ? '' : ' en ' . $u['temporada'] ) . '. Lo normal son ' . self::n( $u['dias_alto_mediana'], 1 ) . '.';
		}
		if ( ! empty( $u['suma_mediana'] ) && $u['suma_mediana'] >= 100 ) {
			$d = round( 100 * ( $u['suma'] / $u['suma_mediana'] - 1 ) );
			return abs( $d ) < 10 ? ( $corta ? 'En' : 'En ' . $u['temporada'] . ', en' ) . ' Madrid hubo casi el mismo polen que en un año normal.' : ( $corta ? 'En' : 'En ' . $u['temporada'] . ', en' ) . ' Madrid hubo un ' . abs( $d ) . ' % ' . ( $d > 0 ? 'más' : 'menos' ) . ' que en un año normal.';
		}
		return 'En Madrid hay tan poco que no llega a nivel alto.';
	}

	/** Las fichas del hub: once grandes y catorce pequeñas. */
	private static function fichas() {
		$F = self::dato( 'tipos.json' ); $T = self::tipos(); $E = self::escala();
		if ( ! $F ) { return ''; }
		$g = ''; $p = ''; $ch = '';
		foreach ( $T as $k => $t ) {
			if ( empty( $F['tipos'][ $k ] ) ) { continue; }
			$z = $F['tipos'][ $k ]; $u = $z['ultimo']; $c = self::con_escala( $k ); $url = self::u( 'madrid/' . $t['slug'] . '/' );
			if ( $c ) {
				$ch .= '<a class="cgem-chip" href="#t-' . $t['slug'] . '">' . $z['nombre'] . '</a>';
				$g  .= '<article id="t-' . $t['slug'] . '"><div class="cgem-tph"><h3>' . $z['nombre'] . '<em>' . $t['lat'] . '</em></h3>' . self::ni( $u['nivel'], 'Madrid: ' . $u['nivel'] ) . '</div><p>' . $t['que'] . '</p>' . self::tira( $z['calendario'], true )
					. self::fila_dl( array(
						'Cuándo'   => 'En Madrid, sobre todo en ' . self::meses( $z['meses_fuertes'] ) . '.',
						'Alergia'  => $t['al'],
						'Dónde'    => $t['donde'],
						'Parientes' => $t['par'],
						'Escala'   => 'Alto: más de ' . $E[ $k ]['alto_por_encima_de'] . ' granos por m³.',
						( isset( $z['ultima_completa']['temporada'] ) ? $z['ultima_completa']['temporada'] : 'Año' ) => self::frase_anio( $k, (array) $z['ultima_completa'], true ),
					) ) . '<a class="cgem-ir" href="' . $url . '">Ver ' . $t['n'] . ' en Madrid, día a día →</a></article>';
			} else {
				$p .= '<article><h4>' . $z['nombre'] . '</h4><p>' . $t['que'] . '</p>' . self::tira( $z['calendario'], false ) . self::fila_dl( array( 'Alergia' => $t['al'], 'Parientes' => $t['par'] ) ) . '<a class="cgem-ir" href="' . $url . '">Ver en Madrid →</a></article>';
			}
		}
		return self::sec( 'tipos', 'Los tipos de polen, uno a uno', 'Qué planta es, cuándo está en el aire y cuánta alergia da. Los meses y los niveles son los medidos en Madrid. En otras zonas la temporada puede adelantarse o retrasarse.' )
			. '<div class="cgem-of" style="margin-bottom:18px">' . $ch . '</div><div class="cgem-tp">' . $g . '</div>' . self::LEY
			. '<details class="cgem-pl"><summary>Otros 14 tipos que también se cuentan<small>Sin escala oficial</small></summary><div class="cgem-pld"><p class="cgem-d" style="margin:0 0 14px">La red los cuenta, pero no tienen niveles oficiales. El azul oscuro marca su época fuerte en Madrid. «Parientes» son las plantas con las que puede haber reacción cruzada: si das alergia a una, puedes notar la otra.</p><div class="cgem-tp mini">' . $p . '</div></div></details>';
	}

	private static function comp( $k ) {
		$F = self::dato( 'tipos.json' ); $z = $F ? $F['tipos'][ $k ] : null; $u = $z ? $z['ultima_completa'] : null;
		if ( ! $u || ! isset( $u['dias_alto_mediana'] ) ) { return ''; }
		return '<div class="cgem-c s4"><p class="cgem-t">' . $z['nombre'] . '</p><p class="cgem-v cgem-g">' . $u['dias_alto'] . '<span> días altos</span></p><p class="cgem-l">Lo normal son ' . self::n( $u['dias_alto_mediana'], 1 ) . '</p><p class="cgem-d">Mediana de ' . $u['antes'] . ' años, desde ' . $u['desde'] . '. El día de más polen fue el ' . self::fe( $u['pico_fecha'] ) . ': ' . self::n( $u['pico'] ) . ' granos por m³.</p></div>';
	}
	private static function anio_rotulo() { $F = self::dato( 'tipos.json' ); return 'El año ' . ( isset( $F['tipos']['gramineas']['ultima_completa']['temporada'] ) ? $F['tipos']['gramineas']['ultima_completa']['temporada'] : 'pasado' ); }
	private static function anio() {
		$F = self::dato( 'tipos.json' );
		if ( ! $F || empty( $F['tipos']['gramineas']['ultima_completa']['temporada'] ) ) { return ''; }
		$y = $F['tipos']['gramineas']['ultima_completa']['temporada'];
		return self::sec( 'ano', 'Cómo fue ' . $y . ' en Madrid', 'Días de nivel alto en la ciudad, frente a un año normal.' ) . '<div class="cgem-m">' . self::comp( 'gramineas' ) . self::comp( 'platano' ) . self::comp( 'olivo' ) . '</div>';
	}

	private static function tabla_escala( $solo = '' ) {
		$f = '';
		foreach ( self::escala() as $k => $e ) {
			if ( empty( $e['alto_por_encima_de'] ) || ( $solo && $k !== $solo ) ) { continue; }
			$f .= '<tr><td>' . $e['nombre'] . '</td><td>1 a ' . ( $e['moderado_desde'] - 1 ) . '</td><td>' . $e['moderado_desde'] . ' a ' . $e['alto_por_encima_de'] . '</td><td>&gt; ' . $e['alto_por_encima_de'] . '</td></tr>';
		}
		return self::sec( 'escala', 'Cómo se lee la escala', 'Granos de polen por metro cúbico de aire, en la media de un día. Cada planta tiene la suya, porque no todas dan síntomas con la misma cantidad.' )
			. '<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Tipo</th><th>Bajo</th><th>Moderado</th><th>Alto</th></tr></thead><tbody>' . $f . '</tbody></table><p class="cgem-d" style="margin-top:12px">Umbrales de la Red Española de Aerobiología. Los de gramíneas y ortigas son los que usa el Comité de Aerobiología de la SEAIC.</p></div>';
	}

	private static function faq( $q ) {
		self::$faq = $q; $o = '';
		foreach ( $q as $a => $b ) { $o .= '<details><summary><h3>' . $a . '</h3></summary><div class="cgem-apc"><p>' . $b . '</p></div></details>'; }
		return self::sec( 'preguntas', 'Preguntas frecuentes' ) . '<div class="cgem-ac">' . $o . '</div>';
	}

	private static function reutilizar( $titulo, $url, $csv = 'madrid.csv', $red = 'la Red Palinocam, Comunidad de Madrid', $que = 'El CSV trae las mediciones de los diez captadores de Madrid de los dos últimos años.' ) {
		$embed = true;
		$hoy  = wp_date( 'Y-m-d' );
		$cita = 'CalentamientoGlobal.es (' . substr( $hoy, 0, 4 ) . '). ' . $titulo . ', con datos de ' . $red . '. ' . $url . ' · consultado el ' . self::fe( $hoy, true ) . ' · CC BY 4.0';
		$cod  = '<iframe src="' . $url . '?embed=1" width="100%" height="420" style="border:0" loading="lazy" title="' . $titulo . ' · calentamientoglobal.es"></iframe><p style="font:13px/1.4 sans-serif;margin:6px 0 0">Gráfico: <a href="' . $url . '">' . $titulo . ' · CalentamientoGlobal.es</a> · datos de ' . $red . '</p>';
		return self::sec( 'reutilizar', 'Llévate los datos', 'Puedes usarlos en tu web o en tu trabajo. Solo pedimos que cites la fuente.' ) . '<div class="cgem-c s12"><div class="cgem-re"><a href="' . self::BASE . $csv . '" download data-cgp="descarga_datos" data-f="csv">Descargar CSV</a>'
			. ( $embed ? '<button type="button" data-cgp="insertar_copiado" data-c="' . esc_attr( $cod ) . '">Copiar código para insertar</button>' : '' )
			. '<button type="button" data-cgp="cita_copiada" data-c="' . esc_attr( $cita ) . '">Copiar cita</button></div><p class="cgem-d" style="margin-top:12px">' . $que . '</p></div>';
	}

	const FU = '<p class="cgem-fu">Mediciones: Red Palinocam, Comunidad de Madrid (CC BY 4.0). Tiempo previsto: ECMWF (CC BY 4.0). Tiempo medido: AEMET. Sobre las plantas: «Aerobiología y polinosis en Castilla y León» (Junta de Castilla y León), informes de la Red Palinocam y SEAIC. Esta página informa del polen en el aire y no sustituye al consejo de un alergólogo.</p>';

	/** Un año día a día: la línea de la temporada, la franja habitual y el corte de nivel alto. */
	private static function grafico( $d, $k, $lugar = 'Madrid', $desde = '2010' ) {
		$e = self::escala(); $alto = self::con_escala( $k ) ? $e[ $k ]['alto_por_encima_de'] : 0;
		$s = array(); foreach ( $d['serie'] as $x ) { $s[ $x[0] ] = $x[1]; }
		$f = array_keys( $s ); $fin = end( $f ); $n = 365; $t0 = strtotime( $fin . ' 12:00:00 UTC' ) - ( $n - 1 ) * 86400;
		$W = 1100; $H = 330; $B = 290; $mx = max( 20, $alto * 1.2 ); $P = array();
		for ( $i = 0; $i < $n; $i++ ) {
			$t = $t0 + $i * 86400; $j = min( 364, (int) gmdate( 'z', $t ) - ( gmdate( 'L', $t ) && (int) gmdate( 'z', $t ) > 58 ? 1 : 0 ) );
			$v = isset( $s[ gmdate( 'Y-m-d', $t ) ] ) ? $s[ gmdate( 'Y-m-d', $t ) ] : null; $c = $d['costumbre_dia_del_anio'] ? $d['costumbre_dia_del_anio'][ $j ] : null;
			$P[] = array( $t, $v, $c ); $mx = max( $mx, (float) $v, $c ? $c[2] : 0 );
		}
		$x = function ( $i ) use ( $W, $n ) { return round( 56 + $i * ( $W - 76 ) / ( $n - 1 ) ); };
		$y = function ( $v ) use ( $B, $mx ) { return round( $B - ( $B - 20 ) * log( 1 + $v ) / log( 1 + $mx * 1.1 ) ); };
		$up = array(); $dn = array(); $l = ''; $pen = false; $mes = ''; $hueco = 0;
		foreach ( $P as $i => $q ) {
			if ( $q[2] ) { $up[] = $x( $i ) . ',' . $y( $q[2][2] ); array_unshift( $dn, $x( $i ) . ',' . $y( $q[2][0] ) ); }
			if ( null === $q[1] ) { if ( ++$hueco > 3 ) { $pen = false; } } else { $hueco = 0; $l .= ( $pen ? 'L' : 'M' ) . $x( $i ) . ',' . $y( $q[1] ); $pen = true; }
			if ( 15 === (int) gmdate( 'j', $q[0] ) ) { $mes .= '<text x="' . $x( $i ) . '" y="' . ( $H - 12 ) . '" font-size="15" text-anchor="middle">' . substr( self::MES[ gmdate( 'n', $q[0] ) - 1 ], 0, 3 ) . '</text>'; }
		}
		$o = '<div class="cgem-grf"><svg class="cgem-gr" viewBox="0 0 ' . $W . ' ' . $H . '" role="img" aria-label="' . $d['nombre'] . ' en ' . $lugar . ', día a día, en los últimos doce meses">' . ( $up ? '<path d="M' . implode( 'L', array_merge( $up, $dn ) ) . 'Z" fill="#cfe3f7"/>' : '' );
		if ( $alto ) { $o .= '<line x1="56" x2="' . ( $W - 20 ) . '" y1="' . $y( $alto ) . '" y2="' . $y( $alto ) . '" stroke="#cb181d" stroke-dasharray="6 5"/>'; }
		$o .= '<path d="' . $l . '" fill="none" stroke="#1d1d1f" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>';
		$pr = 999;
		foreach ( array( 0, 10, 50, 200, 1000, 5000 ) as $v ) { if ( $v <= $mx && $pr - $y( $v ) > 18 ) { $o .= '<text x="48" y="' . ( $y( $v ) + 5 ) . '" font-size="15" text-anchor="end">' . self::n( $v ) . '</text>'; $pr = $y( $v ); } }
		return $o . $mes . '</svg></div><div class="cgem-ley" style="color:#3a3a3f"><span><i style="background:#1d1d1f"></i>Últimos 12 meses</span>' . ( $up ? '<span><i style="background:#cfe3f7;height:12px"></i>Lo habitual (la mitad central de los días, desde ' . $desde . ')</span>' : '' ) . ( $alto ? '<span><i style="background:#cb181d"></i>Nivel alto: más de ' . $alto . '</span>' : '' ) . '</div><p class="cgem-d">Granos por m³. La escala vertical se comprime hacia arriba para que se vean los días bajos.</p>';
	}

	/* ------------------------------------------------------------ Páginas */

	public static function contenido( $c ) {
		if ( is_admin() || ! in_the_loop() || ! is_main_query() || ! is_singular() ) { return $c; }
		$r = self::ruta();
		if ( ! $r || '404' === $r[0] || (int) get_the_ID() !== self::pagina() ) { return $c; }
		try {
			$m = 'pag_' . $r[0]; $h = self::$m( $r[1] );
		} catch ( \Throwable $e ) {
			error_log( 'cg-polen: ' . $e->getMessage() . ' en ' . $e->getLine() );
			$h = '';
		}
		if ( ! $h ) { $h = '<header class="cgem-cab"><h1 class="cgem-h1 n">' . preg_replace( '/:.*$/', '', self::titulo( 'Polen en España hoy' ) ) . '</h1><p class="cgem-entr">Ahora mismo no podemos leer los datos. Vuelve a intentarlo en unos minutos.</p></header>'; }
		return '<style>' . file_get_contents( __DIR__ . '/inc/estilo.css' ) . '</style><div class="cgem cgem-o"><div class="cgem-w">' . $h . '</div></div>';
	}

	private static function domina( $d ) {
		$t = self::por_tipo( $d['tipos'] );
		return $d['domina'] && isset( $t[ $d['domina'] ] ) ? $t[ $d['domina'] ] : null;
	}
	private static function frase_dom( $d, $en ) {
		$x = self::domina( $d ); $T = self::tipos();
		if ( ! $x ) { return 'El último recuento' . $en . ', del ' . self::fe( $d['fecha_dato'] ) . ', no encontró polen de ningún tipo.'; }
		$u = $x['ultimo'];
		if ( ! isset( $u['granos_m3'] ) && 'bajo' === $u['nivel'] && count( $d['empatan'] ) > 1 ) { return 'El último parte' . $en . ', del ' . self::fe( $u['fecha'] ) . ', no pasa de nivel <b>bajo</b> en ninguno de sus tipos.'; }
		if ( ! isset( $u['granos_m3'] ) ) { return 'El último parte' . $en . ', del ' . self::fe( $u['fecha'] ) . ', da nivel <b>' . $u['nivel'] . '</b> de ' . self::nombres( $d['empatan'] ) . '.'; }
		return 'El último recuento' . $en . ', del ' . self::fe( $u['fecha'] ) . ', da ' . ( $u['nivel'] ? 'nivel <b>' . $u['nivel'] . '</b> de ' : '' ) . $T[ $x['tipo'] ]['n'] . ': ' . self::granos( $u['granos_m3'] ) . ' por metro cúbico.';
	}
	private static function frase_prev() {
		$P = self::prevs(); $T = self::tipos(); $o = '';
		foreach ( $P as $k => $z ) { $o .= ' Para los próximos días esperamos ' . $T[ $k ]['n'] . ' en nivel ' . self::lista( array_values( array_unique( array_column( $z['dias'], 'nivel' ) ) ) ) . '.'; }
		return $o;
	}
	private static function negro( $d, $t, $pie, $bt = '' ) {
		$x = self::domina( $d );
		if ( ! $x ) { return '<p class="cgem-t">' . $t . '</p><p class="cgem-v cgem-g">Sin polen</p><p class="cgem-d cgem-pie">' . $pie . '</p>' . $bt; }
		$u = $x['ultimo']; $e = isset( $d['empatan'] ) ? count( $d['empatan'] ) : 1;
		if ( $e > 1 ) { return '<p class="cgem-t">' . $t . '</p><p class="cgem-v cgem-g">Nivel ' . $u['nivel'] . '</p><p class="cgem-l">' . self::may( preg_replace( '/, y de /', ', y ', self::nombres( $d['empatan'] ) ) ) . '</p>' . self::barra( $u['nivel'] ) . '<p class="cgem-d cgem-pie">' . $pie . '</p>' . $bt; }
		return '<p class="cgem-t">' . $t . '</p><p class="cgem-v cgem-g">' . $x['nombre'] . '</p><p class="cgem-l">' . ( isset( $u['granos_m3'] ) ? ( $u['nivel'] ? 'Nivel ' . $u['nivel'] . ': ' : '' ) . self::granos( $u['granos_m3'] ) . ' por m³' : 'Nivel ' . $u['nivel'] ) . '</p>' . ( $u['nivel'] ? self::barra( $u['nivel'] ) : '' ) . '<p class="cgem-d cgem-pie">' . $pie . '</p>' . $bt;
	}

	private static function pag_hub() {
		$M = self::dato( 'madrid.json' );
		if ( ! $M || ! self::escala() || ! self::dato( 'tipos.json' ) ) { return ''; }
		$d = self::domina( $M ); $niv = $d ? (string) $d['ultimo']['nivel'] : 'sin polen'; $mes = (int) wp_date( 'n' ); $T = self::tipos(); $F = self::dato( 'tipos.json' ); $ahora = array();
		foreach ( $F['tipos'] as $k => $z ) { if ( self::con_escala( $k ) && in_array( $mes, $z['meses_fuertes'], true ) && max( $z['calendario'] ) > 0 ) { $ahora[] = $T[ $k ]['n']; } }
		$fr = self::frase_dom( $M, ' en Madrid' ) . self::frase_varias() . ( $ahora ? ' En ' . self::MES[ $mes - 1 ] . ' está allí la época fuerte de ' . ( count( $ahora ) > 1 && strpos( implode( '', $ahora ), ' y ' ) ? preg_replace( '/, ([^,]+)$/', ', y de $1', implode( ', ', $ahora ) ) : self::lista( $ahora ) ) . '.' : '' );
		$h  = self::cab( $M['fecha_dato'], 'Polen en España hoy', 'Niveles por ciudad y previsión', $fr, array( 'mapa' => 'Ciudades', 'tipos' => 'Tipos de polen', 'calendario' => 'Calendario', 'ano' => self::anio_rotulo(), 'escala' => 'La escala', 'preguntas' => 'Preguntas' ) );
		$h .= '<div class="cgem-m"><div class="cgem-c cgem-negro s7">' . self::negro( $M, 'Madrid', 'Medido el ' . self::fe( $M['fecha_dato'] ) . '.', '<a class="cgem-bt" style="margin-top:14px" href="' . self::u( 'madrid/' ) . '">Ver el polen en Madrid</a>' ) . '</div><div class="cgem-c cgem-azul s5">' . self::azul( 'Previsión experimental. Su acierto está en la página de Madrid.' ) . '</div></div>';
		$C = self::ciudades();
		$svg = preg_replace_callback( '/<path data-p="([^"]+)" d="([^"]+)"[^>]*>(?:<\/path>)?/', function ( $m ) use ( $C ) {
			$c = isset( self::MEDIDAS[ $m[1] ] ) && isset( $C[ self::MEDIDAS[ $m[1] ] ] ) ? $C[ self::MEDIDAS[ $m[1] ] ] : null;
			if ( $c ) { return '<a href="' . self::u( $c['slug'] . '/' ) . '" aria-label="' . $c['nombre'] . ': ' . ( $c['viejo'] ? 'sin dato reciente' : ( 'sin polen' === $c['nivel'] ? '' : 'nivel ' ) . $c['nivel'] ) . '"><path fill="' . ( $c['viejo'] ? '#6f9fd0' : ( 'sin polen' === $c['nivel'] ? '#9a9aa3' : self::COL[ (string) $c['nivel'] ] ) ) . '" d="' . $m[2] . '"><title>' . $c['nombre'] . '</title></path></a>'; }
			return '<path fill="' . ( in_array( $m[1], array( 'las-palmas', 'tenerife' ), true ) ? '#dcdce2' : '#dbe8f5' ) . '" d="' . $m[2] . '"></path>';
		}, file_get_contents( __DIR__ . '/inc/mapa.svg' ) );
		$ley = '';
		foreach ( array( 'bajo', 'moderado', 'alto' ) as $l ) { $ley .= '<span><i style="background:' . self::COL[ $l ] . '"></i><span><b>Nivel ' . $l . '</b></span></span>'; }
		$h .= self::sec( 'mapa', 'Las 14 ciudades que miden', 'El color es el del polen que más pesa en su última medición. Toca una para ver todos sus tipos.' )
			. '<div class="cgem-c s12"><div class="cgem-mapa2">' . $svg . '<div class="cgem-ley2">' . $ley . '<span><i style="background:#9a9aa3"></i><span><b>Sin polen</b></span></span><span><i style="background:#6f9fd0"></i><span><b>Sin dato reciente</b><em>Su red lleva más de tres semanas sin publicar. La de Castilla y León para cada invierno</em></span></span><span><i style="background:#dbe8f5"></i><span><b>Sin medición abierta</b><em>Preparamos una previsión con el modelo europeo Copernicus</em></span></span><span><i style="background:#dcdce2"></i><span><b>Canarias</b><em>Queda fuera de ese modelo</em></span></span></div></div></div>' . self::tabla_ciudades( $C );
		$h .= self::fichas();
		$h .= self::sec( 'calendario', 'Qué polen toca cada mes', 'El nivel habitual en Madrid en el momento fuerte de cada mes, con las mediciones desde 2010.' ) . self::calendario();
		$h .= self::anio() . self::tabla_escala();
		$h .= self::faq( array(
			'¿Qué polen da más alergia en España?' => 'El de las gramíneas, según la Sociedad Española de Alergología (SEAIC). En el sur pesa mucho el del olivo y en la costa mediterránea, el de la parietaria. En invierno manda el ciprés.',
			'¿Qué diferencia hay entre medir y calcular?' => 'Un captador aspira aire y un técnico cuenta los granos: eso es una medición. Un modelo calcula cuánto polen debería haber según la vegetación y el tiempo. En Madrid lo hemos comparado y el modelo europeo se queda muy corto: no señaló ninguno de los días de nivel alto de gramíneas de 2025 y 2026.',
			'¿Por qué solo hay 14 ciudades?' => 'Porque son las que publican sus mediciones en abierto y dejan reutilizarlas. Hay más redes que miden en España, pero hace falta su permiso.',
			'¿Por qué no está Canarias?' => 'Porque el modelo europeo no llega hasta las islas y no hemos encontrado mediciones abiertas y al día.',
			'¿Qué hago si tengo síntomas?' => 'Consulta a tu médico o a un alergólogo. Aquí contamos cuánto polen hay en el aire, no qué tratamiento seguir.',
		) );
		return $h . self::reutilizar( 'Polen en Madrid hoy', self::u( 'madrid/' ) ) . self::FU;
	}

	private static function tipos_de( $L, $nota ) {
		$T = self::tipos(); $con = ''; $sin = ''; $n = 0;
		usort( $L, function ( $a, $b ) { return $b['ultimo']['granos_m3'] <=> $a['ultimo']['granos_m3']; } );
		foreach ( $L as $z ) {
			$url = self::u( 'madrid/' . $T[ $z['tipo'] ]['slug'] . '/' ); $u = $z['ultimo'];
			if ( $u['granos_m3'] > 0 ) {
				$n++;
				$con .= '<div class="cgem-c s4"><p class="cgem-t">' . $z['nombre'] . '</p><p class="cgem-v cgem-md">' . self::n( $u['granos_m3'], 1 ) . '<span>&nbsp;' . ( 1.0 === (float) $u['granos_m3'] ? 'grano' : 'granos' ) . '/m³</span></p>' . self::ni( $u['nivel'] ) . '<p class="cgem-d">' . self::fe( $u['fecha'] ) . ( ! empty( $u['tendencia'] ) && 'estable' !== $u['tendencia'] ? ' · ' . $u['tendencia'] : '' ) . '</p><p class="cgem-d cgem-pie"><a href="' . $url . '" style="color:#b23a10;font-weight:600;text-decoration:none">Ver ' . $T[ $z['tipo'] ]['n'] . ' →</a></p></div>';
			} else { $sin .= '<a class="cgem-chip" style="background:#f2f2f4" href="' . $url . '">' . $z['nombre'] . '</a>'; }
		}
		$s = 1 === $n % 3 ? 's8' : ( 2 === $n % 3 ? 's4' : 's12' );
		return self::sec( 'tipos', 'Tipo a tipo', $nota ) . '<div class="cgem-m">' . $con . ( $sin ? '<div class="cgem-c ' . $s . '"><p class="cgem-t">A cero en su último recuento</p><div class="cgem-of" style="margin-top:6px">' . $sin . '</div></div>' : '' ) . '</div>';
	}

	private static function tabla_cap( $C, $k, $solo = '' ) {
		usort( $C, function ( $a, $b ) use ( $k ) { return strcmp( $b['tipos'][ $k ][2], $a['tipos'][ $k ][2] ); } );
		$f = '';
		foreach ( $C as $c ) { $v = $c['tipos'][ $k ]; $f .= '<tr><td><b><a href="' . self::u( 'madrid/' . self::slug_cap( $c ) . '/' ) . '">' . $c['nombre'] . '</a></b></td><td>' . self::ni( $v[1] ) . '</td><td>' . self::n( $v[0], 1 ) . '</td><td>' . self::fc( $v[2] ) . '</td></tr>'; }
		return '<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Captador</th><th>Nivel</th><th>Granos</th><th>Medido</th></tr></thead><tbody>' . $f . '</tbody></table></div>';
	}

	private static function pag_ciudad() {
		$M = self::dato( 'madrid.json' ); $T = self::tipos();
		if ( ! $M || ! self::escala() ) { return ''; }
		$d = self::domina( $M ); $k = $d ? $d['tipo'] : 'gramineas'; $quien = array();
		foreach ( $M['captadores'] as $c ) { if ( in_array( $c['id'], self::CIUDAD, true ) && $c['tipos'][ $k ][2] === $M['fecha_dato'] ) { $quien[] = self::nom_cap( $c['nombre'] ); } }
		$pie = 'Medido el ' . self::fe( $M['fecha_dato'] ) . ( $quien ? ' en ' . self::lista( $quien ) . ( count( $quien ) < 3 ? ', ' . ( 1 === count( $quien ) ? 'uno' : 'dos' ) . ' de los tres captadores de la ciudad' : '' ) : '' ) . '. El polen se cuenta al microscopio y se publica con varios días de retraso.';
		$h  = self::cab( $M['fecha_dato'], 'Polen en Madrid hoy', 'Niveles por tipo y previsión', self::frase_dom( $M, '' ) . self::frase_prev(), array( 'prevision' => 'Previsión', 'tipos' => 'Tipos', 'captadores' => 'Captadores', 'ano' => self::anio_rotulo(), 'calendario' => 'Calendario', 'escala' => 'La escala', 'acierto' => 'El acierto' ), array( 'Polen en España' => self::u(), 'Madrid' => '' ) );
		$h .= '<div class="cgem-m"><div class="cgem-c cgem-negro s7">' . self::negro( $M, 'Lo que más hay en el aire', $pie ) . '</div><div class="cgem-c cgem-azul s5" id="prevision">' . self::azul() . '</div></div>';
		$h .= self::tipos_de( $M['tipos'], 'Los 25 tipos de polen que cuenta la red, con su última medición. Toca uno para verlo día a día.' );
		$h .= self::sec( 'captadores', 'Captador a captador', self::may( $T[ $k ]['n'] ) . ' en los diez captadores de la Comunidad de Madrid, en granos por m³. Cada uno publica a su ritmo: mira la fecha.' ) . self::tabla_cap( $M['captadores'], $k );
		$h .= self::anio() . self::sec( 'calendario', 'Qué polen toca cada mes', 'El nivel habitual en Madrid en el momento fuerte de cada mes, con las mediciones desde 2010.' ) . self::calendario() . self::tabla_escala();
		$h .= self::tabla_acierto();
		$h .= self::faq( array(
			'¿Por qué el último dato no es de hoy?' => 'Porque el polen se cuenta al microscopio. Cada captador recoge aire durante 24 horas, un técnico cuenta los granos y la red publica el resultado días después. Por eso ponemos la fecha en cada cifra.',
			'¿Qué polen hay en Madrid en invierno?' => 'Sobre todo el de ciprés y arizónica, que aparece en otoño y suele tener su momento fuerte en febrero. También hay fresno, olmo y algo de aliso.',
			'¿Cuándo empieza el polen de gramíneas en Madrid?' => 'Lo habitual es que suba en abril y que mayo sea el mes más fuerte. Baja en junio y en julio queda poco.',
			'¿De dónde salen los datos?' => 'De la Red Palinocam de la Comunidad de Madrid, que tiene diez captadores, tres de ellos en la ciudad. La cifra de Madrid es la media de los que tienen dato ese día.',
		) );
		return $h . self::reutilizar( 'Polen en Madrid hoy', self::u( 'madrid/' ) ) . self::FU;
	}

	private static function tabla_acierto() {
		$p = self::dato( 'prevision/madrid.json' ); $T = self::tipos(); $f = '';
		if ( ! $p || empty( $p['acierto'] ) ) { return ''; }
		foreach ( $p['acierto'] as $k => $a ) { $f .= '<tr><td>' . self::may( $T[ $k ]['n'] ) . '</td><td><b>' . $a['detecta'][0] . '</b><br>(entre ' . $a['detecta'][1] . ' y ' . $a['detecta'][2] . ')</td><td><b>' . $a['acierta'][0] . '</b><br>(entre ' . $a['acierta'][1] . ' y ' . $a['acierta'][2] . ')</td><td>' . $a['altos'] . '</td></tr>'; }
		return self::sec( 'acierto', 'Cuánto acierta la previsión', 'Es un cálculo nuestro: junta la última medición, el calendario de Madrid y el tiempo previsto. Lo probamos en 2024, 2025 y 2026 sin que conociera esos años.' ) . '<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Un día antes</th><th>De 100 días altos, avisa de</th><th>De 100 avisos, se cumplen</th><th>Días altos</th></tr></thead><tbody>' . $f . '</tbody></table><p class="cgem-d" style="margin-top:12px">No damos previsión de olivo ni de ortigas: en las pruebas no acierta lo suficiente.</p></div>';
	}

	private static function pag_tipo( $k ) {
		$d = self::dato( 'madrid/tipo/' . $k . '.json' ); $M = self::dato( 'madrid.json' ); $T = self::tipos(); $t = $T[ $k ]; $E = self::escala();
		if ( ! $d || ! $M || ! $E ) { return ''; }
		$u = $d['ultimo']; $esc = self::con_escala( $k ); $z = self::prev( $k ); $fu = self::meses( $d['meses_fuertes'] );
		$fr = 'El último recuento, del ' . self::fe( $u['fecha'] ) . ', ' . ( $u['granos_m3'] > 0 ? 'da ' . ( $u['nivel'] ? 'nivel <b>' . $u['nivel'] . '</b>: ' : '' ) . self::granos( $u['granos_m3'] ) . ' por metro cúbico' : 'no encontró polen de ' . $t['n'] ) . '. En Madrid, su época fuerte es ' . $fu . '.';
		$nav = array( 'dia' => 'Día a día', 'captadores' => 'Captadores', 'anos' => 'Año a año', 'planta' => 'La planta' ); if ( $esc ) { $nav['escala'] = 'La escala'; }
		$h  = self::cab( $u['fecha'], 'Polen de ' . $t['n'] . ' en Madrid', $esc ? ( $z ? 'Nivel, previsión y calendario' : 'Nivel y calendario' ) : 'Última medición y calendario', $fr, $nav, array( 'Polen en España' => self::u(), 'Madrid' => self::u( 'madrid/' ), $d['nombre'] => '' ) );
		$h .= '<div class="cgem-m"><div class="cgem-c cgem-negro s7"><p class="cgem-t">Última medición</p><p class="cgem-v cgem-g">' . ( $u['granos_m3'] > 0 ? self::n( $u['granos_m3'], 1 ) . '<span> granos/m³</span>' : 'Sin polen' ) . '</p>' . ( $esc ? self::barra( $u['nivel'] ) : '' ) . '<p class="cgem-d cgem-pie">Medido el ' . self::fe( $u['fecha'] ) . ' con ' . ( 1 === (int) $u['captadores'] ? 'uno' : (int) $u['captadores'] ) . ' de los tres captadores de la ciudad.</p></div><div class="cgem-c cgem-azul s5">';
		if ( $z ) { $h .= '<p class="cgem-t">Previsión</p>' . self::prev_html( $z ) . '<p class="cgem-d cgem-pie">' . self::acierto( $z ) . '</p>'; }
		else { $h .= '<p class="cgem-t">Su época fuerte en Madrid</p><p class="cgem-v cgem-md">' . self::may( $fu ) . '</p><p class="cgem-d cgem-pie">En esos meses cae al menos el 70 % de su polen en un año normal.' . ( in_array( $k, array( 'olivo', 'urticaceas' ), true ) ? ' No damos previsión: en las pruebas no acierta lo suficiente.' : '' ) . '</p>'; }
		$h .= '</div></div>' . self::sec( 'dia', 'Día a día, el último año' ) . '<div class="cgem-c s12">' . self::grafico( $d, $k ) . '</div>';
		$h .= self::sec( 'captadores', 'En cada captador', 'Última medición de ' . $t['n'] . ' en la Comunidad de Madrid, en granos por m³.' ) . self::tabla_cap( $M['captadores'], $k );
		if ( ! empty( $d['completas'] ) ) {
			$f = ''; $uc = (array) ( isset( $d['ultima_completa'] ) ? $d['ultima_completa'] : array() );
			foreach ( array_reverse( $d['completas'] ) as $c ) { $f .= '<tr><td><b>' . $c['temporada'] . '</b></td>' . ( $esc ? '<td>' . $c['dias_alto'] . '</td>' : '' ) . '<td>' . self::n( $c['pico'] ) . '</td><td>' . self::fe( $c['pico_fecha'], (int) substr( $c['pico_fecha'], 0, 4 ) !== (int) $c['temporada'] ) . '</td></tr>'; }
			$h .= self::sec( 'anos', 'Año a año', self::frase_anio( $k, $uc ) . ( in_array( $k, array( 'cipres', 'aliso', 'avellano', 'fresno', 'olmo' ), true ) ? ' Cada temporada va de octubre a septiembre.' : '' ) ) . '<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Año</th>' . ( $esc ? '<th>Días altos</th>' : '' ) . '<th>Máximo</th><th>Día del máximo</th></tr></thead><tbody>' . $f . '</tbody></table><p class="cgem-d" style="margin-top:12px">Media de los captadores de la ciudad, en granos por m³. Solo salen los años con datos de al menos el 80 % de los días. El número de captadores con dato ha cambiado con los años.</p></div>';
		}
		$h .= self::sec( 'planta', 'Qué planta es' ) . '<div class="cgem-tp" style="grid-template-columns:1fr"><article><p>' . $t['que'] . '</p>' . self::tira( $d['calendario'], $esc ) . self::fila_dl( array( 'Nombre científico' => '<i>' . $t['lat'] . '</i>', 'Alergia' => $t['al'], 'Dónde se nota' => $t['donde'], 'Parientes' => $t['par'] ? $t['par'] . ' Puede haber reacción cruzada con ellos.' : '' ) ) . '</article></div>';
		if ( $esc ) { $h .= self::tabla_escala( $k ); }
		$q = array( '¿Cuándo hay polen de ' . $t['n'] . ' en Madrid?' => 'Sobre todo en ' . $fu . ', según las mediciones desde 2010.' );
		if ( $esc ) { $q[ '¿Cuándo se considera alto el nivel de ' . $t['n'] . '?' ] = 'Cuando la media del día pasa de ' . $E[ $k ]['alto_por_encima_de'] . ' granos por metro cúbico de aire. Entre ' . $E[ $k ]['moderado_desde'] . ' y ' . $E[ $k ]['alto_por_encima_de'] . ' es moderado.'; }
		$q['¿Por qué el último dato no es de hoy?'] = 'Porque el polen se cuenta al microscopio y la red publica el resultado días después. Por eso ponemos la fecha en cada cifra.';
		$h .= self::faq( $q ) . self::otros_tipos( $k );
		return $h . self::reutilizar( 'Polen de ' . $t['n'] . ' en Madrid', self::u( 'madrid/' . $t['slug'] . '/' ) ) . self::FU;
	}

	private static function otros_tipos( $k ) {
		$o = ''; $T = self::tipos();
		foreach ( $T as $j => $t ) { if ( $j !== $k && self::con_escala( $j ) ) { $o .= '<a class="cgem-chip" href="' . self::u( 'madrid/' . $t['slug'] . '/' ) . '">' . self::may( $t['n'] ) . '</a>'; } }
		return self::sec( 'otros', 'Otros tipos de polen en Madrid' ) . '<div class="cgem-of"><a class="cgem-chip" href="' . self::u( 'madrid/' ) . '"><b>Todos</b></a>' . $o . '</div>';
	}

	private static function pag_captador( $s ) {
		$d = self::dato( 'madrid/captador/' . $s . '.json' ); $M = self::dato( 'madrid.json' );
		if ( ! $d || ! $M || ! self::escala() ) { return ''; }
		$nom = self::nom_cap( $d['nombre'] ); $en = $nom !== $d['nombre']; $con = self::en_cap( $d['nombre'] );
		$h  = self::cab( $d['fecha_dato'], 'Polen en ' . $con . ' hoy', $en ? 'Captador de Madrid capital' : 'Niveles por tipo', self::frase_dom( $d, '' ), array( 'tipos' => 'Tipos', 'ano' => 'Último año', 'otros' => 'Otros captadores', 'escala' => 'La escala' ), array( 'Polen en España' => self::u(), 'Madrid' => self::u( 'madrid/' ), $nom => '' ) );
		$h .= '<div class="cgem-m"><div class="cgem-c cgem-negro s7">' . self::negro( $d, 'Lo que más hay en el aire', 'Medido el ' . self::fe( $d['fecha_dato'] ) . ', hace ' . ( 1 === (int) $d['dias_de_retraso'] ? 'un día' : (int) $d['dias_de_retraso'] . ' días' ) . '. El polen se cuenta al microscopio y se publica con retraso.' ) . '</div><div class="cgem-c cgem-azul s5">' . self::azul( 'Es la previsión de Madrid capital. Para ' . $con . ' no hacemos una propia: el acierto cambia mucho de un captador a otro.' ) . '</div></div>';
		$h .= self::tipos_de( $d['tipos'], 'Los 25 tipos que se cuentan en este captador, con su última medición.' );
		$f = ''; $y = 0; $T = self::tipos();
		foreach ( $d['tipos'] as $z ) {
			if ( ! self::con_escala( $z['tipo'] ) || empty( $z['ultima_completa'] ) ) { continue; }
			$u = $z['ultima_completa'];
			$f .= '<tr><td><a href="' . self::u( 'madrid/' . $T[ $z['tipo'] ]['slug'] . '/' ) . '">' . $z['nombre'] . '</a></td><td>' . $u['temporada'] . '</td><td>' . $u['dias_alto'] . '</td><td>' . ( isset( $u['dias_alto_mediana'] ) ? self::n( $u['dias_alto_mediana'], 1 ) : '·' ) . '</td><td>' . self::n( $u['pico'] ) . ' <small>(' . self::fc( $u['pico_fecha'] ) . ')</small></td></tr>';
		}
		if ( $f ) { $h .= self::sec( 'ano', 'Último año completo en ' . $con, 'Días de nivel alto, frente a lo normal en este captador.' ) . '<div class="cgem-c s12" style="overflow-x:auto"><table class="cgem-tab"><thead><tr><th>Tipo</th><th>Año</th><th>Días altos</th><th>Normal</th><th>Máximo</th></tr></thead><tbody>' . $f . '</tbody></table><p class="cgem-d" style="margin-top:12px">Solo cuentan los años con datos de al menos el 80 % de los días. El punto indica que aún no hay años suficientes para comparar. El máximo va en granos por m³.</p></div>'; }
		$o = '';
		foreach ( $M['captadores'] as $c ) { if ( $c['slug'] !== $s ) { $o .= '<a class="cgem-chip" href="' . self::u( 'madrid/' . self::slug_cap( $c ) . '/' ) . '">' . self::nom_cap( $c['nombre'] ) . '</a>'; } }
		$h .= self::sec( 'otros', 'Otros captadores de la Comunidad de Madrid' ) . '<div class="cgem-of"><a class="cgem-chip" href="' . self::u( 'madrid/' ) . '"><b>Madrid, la media</b></a>' . $o . '</div>' . self::tabla_escala();
		return $h . self::reutilizar( 'Polen en ' . $con . ' hoy', self::u( 'madrid/' . self::slug_cap( $s ) . '/' ) ) . self::FU;
	}

	/* ------------------------------------------------------------ Otras ciudades */

	private static function ciudades() {
		$I = self::dato( 'index.json' ); $o = array(); $hoy = strtotime( wp_date( 'Y-m-d' ) );
		foreach ( $I ? $I['ciudades'] : array() as $k => $c ) {
			if ( empty( $c['slug'] ) ) { continue; }
			$c += array( 'empatan' => 1 );
			$c['viejo'] = ( $hoy - strtotime( $c['fecha_dato'] ) ) / 86400 > self::VIEJO; $o[ $k ] = $c;
		}
		return $o;
	}

	/** Solo con dos o más ciudades con dato reciente, aparte de Madrid. */
	private static function frase_varias() {
		$C = array_filter( self::ciudades(), function ( $c ) { return ! $c['viejo']; } ); $T = self::tipos();
		if ( count( $C ) < 3 ) { return ''; }
		foreach ( array( 'alto', 'moderado' ) as $l ) {
			$n = array();
			foreach ( $C as $c ) { foreach ( $c['tipos'] as $k => $v ) { if ( $l === $v[1] ) { $n[ $k ] = isset( $n[ $k ] ) ? $n[ $k ] + 1 : 1; } } }
			if ( $n ) { arsort( $n ); $k = key( $n ); return ' De las ' . count( $C ) . ' ciudades con dato reciente, ' . $n[ $k ] . ( 1 === $n[ $k ] ? ' tiene' : ' tienen' ) . ' nivel <b>' . $l . '</b> de ' . $T[ $k ]['n'] . '.'; }
		}
		return ' Ninguna de las ' . count( $C ) . ' ciudades con dato reciente pasa de nivel bajo.';
	}

	private static function tabla_ciudades( $C ) {
		$T = self::tipos(); $f = ''; $r = array( 'alto' => 3, 'moderado' => 2, 'bajo' => 1 );
		uasort( $C, function ( $a, $b ) use ( $r ) {
			$x = $a['viejo'] <=> $b['viejo']; if ( $x ) { return $x; }
			$x = ( isset( $r[ $b['nivel'] ] ) ? $r[ $b['nivel'] ] : 0 ) <=> ( isset( $r[ $a['nivel'] ] ) ? $r[ $a['nivel'] ] : 0 );
			return $x ? $x : strcmp( remove_accents( $a['nombre'] ), remove_accents( $b['nombre'] ) );
		} );
		foreach ( $C as $c ) {
			$f .= '<tr><td><b><a href="' . self::u( $c['slug'] . '/' ) . '">' . $c['nombre'] . '</a></b></td><td style="white-space:normal">' . ( $c['domina'] ? self::may( $T[ $c['domina'] ]['n'] ) . ( $c['empatan'] > 1 ? ' y ' . ( 2 === $c['empatan'] ? 'otro más' : 'otros ' . ( $c['empatan'] - 1 ) ) : '' ) : 'Ninguno' ) . '</td><td>' . ( $c['viejo'] ? '<span class="cgem-ni" style="background:#dbe8f5;color:#1d1d1f">Sin dato nuevo</span>' : self::ni( $c['nivel'] ) ) . '</td><td>' . self::fc( $c['fecha_dato'] ) . '</td></tr>';
		}
		return '<div class="cgem-c s12" style="margin-top:16px"><table class="cgem-tab"><thead><tr><th>Ciudad</th><th>Polen con más nivel</th><th>Nivel</th><th>Medido</th></tr></thead><tbody>' . $f . '</tbody></table></div>';
	}

	private static function frase_lugar( $d ) {
		return self::frase_dom( $d, '' ) . ( $d['dias_de_retraso'] > self::VIEJO ? ' Desde entonces su red no ha publicado más datos.' : '' );
	}

	private static function pag_lugar( $s ) {
		$d = self::dato( 'ciudad/' . $s . '.json' ); $T = self::tipos();
		if ( ! $d || ! self::escala() ) { return ''; }
		$n = $d['nombre']; $gr = 'granos' === $d['clase']; $viejo = $d['dias_de_retraso'] > self::VIEJO; $Z = self::por_tipo( $d['tipos'] ); $mes = (int) wp_date( 'n' );
		$cal = array_filter( $Z, function ( $z ) { return ! empty( $z['calendario'] ) && self::con_escala( $z['tipo'] ); } );
		$nav = array( 'tipos' => 'Tipos' ); if ( $gr ) { $nav['dia'] = 'Día a día'; } else { $nav['semanas'] = 'Semana a semana'; }
		if ( $cal ) { $nav['calendario'] = 'Calendario'; $nav['ano'] = 'Último año'; } $nav['escala'] = 'La escala'; $nav['otras'] = 'Otras ciudades';
		$h = self::cab( $d['fecha_dato'], 'Polen en ' . $n . ' hoy', 'Niveles por tipo y calendario', self::frase_lugar( $d ), $nav, array( 'Polen en España' => self::u(), $n => '' ) );
		$pie = ( $gr ? 'Medido el ' : 'Parte del ' ) . self::fe( $d['fecha_dato'] ) . '. ';
		if ( ! $gr ) { $pie .= 'La red publica un parte por semana y para cada invierno, de finales de noviembre a finales de enero.'; }
		elseif ( 'zaragoza' === $s ) { $pie .= 'El Ayuntamiento publica datos muchos días, pero no todos.'; }
		else { $pie .= 'El polen se cuenta al microscopio y se publica por tandas, con días o semanas de retraso.'; }
		$h .= '<div class="cgem-m"><div class="cgem-c cgem-negro s7">' . self::negro( $d, $viejo ? 'Lo que más había en el último dato' : 'Lo que más hay en el aire', $pie ) . '</div><div class="cgem-c cgem-azul s5">';
		// a la derecha: la prevision de su red si es reciente; si no, lo que toca este mes
		$pv = array(); if ( ! $gr && $d['dias_de_retraso'] <= 8 ) { foreach ( $Z as $k => $z ) { if ( $z['ultimo'] && $z['ultimo']['prevision'] && self::con_escala( $k ) ) { $pv[ $k ] = $z['ultimo']['prevision']; } } }
		if ( $pv ) {
			$h .= '<p class="cgem-t">Previsión de la red para estos días</p><div style="display:flex;flex-direction:column;gap:8px;margin-top:10px">';
			$q = array( 'alto' => 0, 'moderado' => 1, 'bajo' => 2, 'sin polen' => 3 ); uasort( $pv, function ( $a, $b ) use ( $q ) { return $q[ $a ] - $q[ $b ]; } );
			foreach ( array_slice( $pv, 0, 5, true ) as $k => $v ) { $h .= '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px"><b>' . self::may( $T[ $k ]['n'] ) . '</b>' . self::ni( $v ) . '</div>'; }
			$h .= '</div><p class="cgem-d cgem-pie">La hace la Junta de Castilla y León para los días siguientes al parte.</p>';
		} elseif ( $cal ) {
			$a = array(); foreach ( $cal as $k => $z ) { if ( $z['calendario'][ $mes - 1 ] >= 2 || ( in_array( $mes, $z['meses_fuertes'], true ) && $z['calendario'][ $mes - 1 ] >= 1 ) ) { $a[ $k ] = $z['calendario'][ $mes - 1 ]; } }
			arsort( $a );
			$h .= '<p class="cgem-t">Lo habitual en ' . self::MES[ $mes - 1 ] . '</p>';
			if ( $a ) { $h .= '<div style="display:flex;flex-direction:column;gap:8px;margin-top:10px">'; $w = array( '', 'bajo', 'moderado', 'alto' ); foreach ( array_slice( $a, 0, 5, true ) as $k => $v ) { $h .= '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px"><b>' . self::may( $T[ $k ]['n'] ) . '</b>' . self::ni( $w[ $v ] ) . '</div>'; } $h .= '</div>'; }
			else { $h .= '<p class="cgem-v cgem-md">Poco polen</p>'; }
			$h .= '<p class="cgem-d cgem-pie">Es lo normal en ' . $n . ' en este mes, según las mediciones desde ' . ( $gr ? $d['desde'] : '2012' ) . '. No es una previsión.</p>';
		} else { $h .= '<p class="cgem-t">Previsión</p><p class="cgem-l">Aún no la damos</p><p class="cgem-d cgem-pie">En ' . $n . ' solo hay mediciones abiertas desde ' . $d['desde'] . '. Con tan pocos años no podemos saber cuánto acertaría.</p>'; }
		$h .= '</div></div>' . ( $gr ? self::tipos_lugar( $d ) : self::tipos_parte( $d ) );
		if ( $gr ) {
			$h .= self::sec( 'dia', 'Día a día, el último año', 'Donde la línea se corta no hay dato publicado.' ); $i = 0;
			foreach ( $d['graficos'] as $k => $g ) { $h .= '<div class="cgem-c s12"' . ( $i++ ? ' style="margin-top:16px"' : '' ) . '><p class="cgem-t">' . $g['nombre'] . '</p>' . self::grafico( $g, $k, $n, $d['desde'] ) . '</div>'; }
		} else { $h .= self::semanas( $d ); }
		if ( $cal ) { $h .= self::cal_lugar( $cal, $n, $gr ? $d['desde'] : '2012' ) . self::anio_lugar( $d, $cal ); }
		$h .= $gr ? self::tabla_escala() : self::sec( 'escala', 'Cómo se lee el nivel' ) . '<div class="cgem-c s12"><p class="cgem-d" style="font-size:16px">La red de Castilla y León no publica los granos por metro cúbico, solo el nivel de cada semana: nulo, bajo, moderado o alto. Lo damos tal como sale en su parte. Cada red pone sus propios cortes, así que un «moderado» de aquí no tiene por qué ser igual que uno de Madrid.</p></div>';
		$q = array( '¿De dónde sale el dato?' => 'De la red de medición: ' . $d['fuente']['red'] . '. Los datos son abiertos y los ponemos con su fecha.' );
		$q['¿Por qué el último dato no es de hoy?'] = $gr ? 'Porque el polen se cuenta al microscopio. Hace falta recoger el aire de todo el día, contar los granos y publicarlos. Por eso ponemos la fecha en cada cifra.' : 'Porque la red publica un parte por semana y descansa en invierno, de finales de noviembre a finales de enero.';
		if ( $cal && isset( $cal['gramineas'] ) ) { $q[ '¿Cuándo hay polen de gramíneas en ' . $n . '?' ] = 'Sobre todo en ' . self::meses( $cal['gramineas']['meses_fuertes'] ) . ', según las mediciones desde ' . ( $gr ? $d['desde'] : '2012' ) . '.'; }
		$h .= self::faq( $q ); $o = '';
		foreach ( self::ciudades() as $c ) { if ( $c['slug'] !== $s ) { $o .= '<a class="cgem-chip" href="' . self::u( $c['slug'] . '/' ) . '">' . $c['nombre'] . '</a>'; } }
		$h .= self::sec( 'otras', 'Otras ciudades' ) . '<div class="cgem-of"><a class="cgem-chip" href="' . self::u() . '"><b>Toda España</b></a>' . $o . '</div>';
		return $h . self::reutilizar( 'Polen en ' . $n . ' hoy', self::u( $s . '/' ), 'ciudad/' . $s . '.csv', $d['fuente']['red'], 'El CSV trae los datos de ' . $n . ' de los dos últimos años.' )
			. '<p class="cgem-fu">' . ( 'zaragoza' === $s ? '' : 'Mediciones: ' ) . $d['fuente']['nombre'] . ' (' . $d['fuente']['licencia'] . ')' . ( 'zaragoza' === $s ? '' : ', ' . $d['fuente']['red'] ) . '. Último dato, del ' . self::fe( $d['fecha_dato'], true ) . '. Esta página informa del polen en el aire y no sustituye al consejo de un alergólogo.</p>';
	}

	/** Con granos: los tipos del último recuento, los que dieron cero y los que llevan más de dos semanas sin salir. */
	private static function tipos_lugar( $d ) {
		$T = self::tipos(); $con = ''; $cero = ''; $sin = ''; $n = 0; $L = $d['tipos']; $f = strtotime( $d['fecha_dato'] );
		usort( $L, function ( $a, $b ) { return $b['ultimo']['granos_m3'] <=> $a['ultimo']['granos_m3']; } );
		foreach ( $L as $z ) {
			$u = $z['ultimo']; $ch = '<a class="cgem-chip" style="background:#f2f2f4" href="' . self::u() . '#' . ( self::con_escala( $z['tipo'] ) ? 't-' . $T[ $z['tipo'] ]['slug'] : 'tipos' ) . '">' . $z['nombre'] . '</a>';
			if ( ( $f - strtotime( $u['fecha'] ) ) / 86400 > 14 ) { $sin .= $ch; }
			elseif ( $u['granos_m3'] > 0 ) { $n++; $con .= '<div class="cgem-c s4"><p class="cgem-t">' . $z['nombre'] . '</p><p class="cgem-v cgem-md">' . self::n( $u['granos_m3'], 1 ) . '<span>&nbsp;' . ( 1.0 === (float) $u['granos_m3'] ? 'grano' : 'granos' ) . '/m³</span></p>' . self::ni( $u['nivel'] ) . '<p class="cgem-d">' . self::fe( $u['fecha'] ) . '</p></div>'; }
			else { $cero .= $ch; }
		}
		$p = ( $cero ? '<p class="cgem-t">A cero ese día</p><div class="cgem-of" style="margin:6px 0 16px">' . $cero . '</div>' : '' ) . ( $sin ? '<p class="cgem-t">Sin recuento en las últimas semanas</p><div class="cgem-of" style="margin-top:6px">' . $sin . '</div>' : '' );
		$s = 1 === $n % 3 ? 's8' : ( 2 === $n % 3 ? 's4' : 's12' );
		return self::sec( 'tipos', 'Tipo a tipo', 'La última medición de cada uno. Toca un tipo para saber qué planta es.' ) . '<div class="cgem-m">' . $con . ( $p ? '<div class="cgem-c ' . $s . '">' . $p . '</div>' : '' ) . '</div>';
	}

	/** Solo niveles: lo que dice el último parte. */
	private static function tipos_parte( $d ) {
		$T = self::tipos(); $f = ''; $sin = ''; $q = array( 'alto' => 0, 'moderado' => 1, 'bajo' => 2, 'sin polen' => 3 ); $L = array();
		foreach ( $d['tipos'] as $z ) { if ( $z['ultimo'] ) { $L[] = $z; } else { $sin .= '<span>' . $z['nombre'] . '</span>'; } }
		usort( $L, function ( $a, $b ) use ( $q ) { return $q[ $a['ultimo']['nivel'] ] - $q[ $b['ultimo']['nivel'] ]; } );
		foreach ( $L as $z ) { $f .= '<tr><td><b><a href="' . self::u() . '#' . ( self::con_escala( $z['tipo'] ) ? 't-' . $T[ $z['tipo'] ]['slug'] : 'tipos' ) . '">' . $z['nombre'] . '</a></b></td><td>' . self::ni( $z['ultimo']['nivel'] ) . '</td><td>' . ( $z['ultimo']['prevision'] ? self::ni( $z['ultimo']['prevision'] ) : '' ) . '</td></tr>'; }
		return self::sec( 'tipos', 'Tipo a tipo', 'Lo que dice el parte del ' . self::fe( $d['fecha_dato'] ) . ': el nivel medido y el que la red esperaba para los días siguientes.' ) . '<div class="cgem-c s12"><table class="cgem-tab"><thead><tr><th>Tipo</th><th>Medido</th><th>Esperado</th></tr></thead><tbody>' . $f . '</tbody></table>' . ( $sin ? '<p class="cgem-t" style="margin-top:18px">No aparecen en ese parte</p><div class="cgem-of" style="margin-top:6px">' . $sin . '</div>' : '' ) . '</div>';
	}

	private static function semanas( $d ) {
		$T = self::tipos(); $c = array( '#e4e4e9', '#a9d9bd', '#f2b705', '#cb181d' ); $f = ''; $w = reset( $d['semanas'] ); $n = count( $w );
		foreach ( $d['semanas'] as $k => $s ) {
			$f .= '<div style="display:grid;grid-template-columns:140px 1fr;gap:10px;align-items:center;margin:7px 0"><b style="font-size:14px;line-height:1.2;position:sticky;left:0;background:#fff;padding:4px 6px 4px 0;z-index:1">' . self::may( $T[ $k ]['n'] ) . '</b><div style="display:grid;grid-template-columns:repeat(' . $n . ',1fr);gap:2px">';
			foreach ( $s as $x ) { $f .= '<i style="display:block;height:24px;border-radius:4px;background:' . ( null === $x[1] ? '#f4f4f6' : $c[ $x[1] ] ) . '" title="' . self::fc( $x[0] ) . '"></i>'; }
			$f .= '</div></div>';
		}
		return self::sec( 'semanas', 'Semana a semana', 'Los ' . $n . ' últimos partes, del ' . self::fe( $w[0][0], true ) . ' al ' . self::fe( $w[ $n - 1 ][0], true ) . '.' ) . '<div class="cgem-c s12"><div class="cgem-grf"><div style="min-width:620px">' . $f . '</div></div>' . str_replace( '>Casi nada<', '>Nulo<', self::LEY ) . '<p class="cgem-d">En las casillas casi blancas el tipo no sale en el parte.</p></div>';
	}

	private static function cal_lugar( $cal, $n, $desde ) {
		$c = array( '#e4e4e9', '#a9d9bd', '#f2b705', '#cb181d' ); $f = '';
		foreach ( $cal as $z ) { $f .= '<tr><th scope="row">' . $z['nombre'] . '</th>'; foreach ( $z['calendario'] as $i => $x ) { $f .= '<td><i style="background:' . $c[ $x ] . '" title="' . self::MES[ $i ] . '"></i></td>'; } $f .= '</tr>'; }
		return self::sec( 'calendario', 'Qué polen toca cada mes', 'El nivel habitual en ' . $n . ' en el momento fuerte de cada mes, con las mediciones desde ' . $desde . '.' ) . '<div class="cgem-c s12"><table class="cgem-cal"><thead><tr><th></th><th>' . implode( '</th><th>', str_split( 'EFMAMJJASOND' ) ) . '</th></tr></thead><tbody>' . $f . '</tbody></table>' . self::LEY . '</div>';
	}

	private static function anio_lugar( $d, $cal ) {
		$f = ''; $gr = 'granos' === $d['clase'];
		foreach ( $cal as $z ) {
			if ( $gr ) { $u = isset( $z['ultima_completa'] ) ? $z['ultima_completa'] : null; if ( ! $u || ! isset( $u['dias_alto_mediana'] ) ) { continue; } $f .= '<tr><td>' . $z['nombre'] . '</td><td>' . $u['temporada'] . '</td><td>' . $u['dias_alto'] . '</td><td>' . self::n( $u['dias_alto_mediana'], 1 ) . '</td><td>' . self::n( $u['pico'] ) . ' <small>(' . self::fc( $u['pico_fecha'] ) . ')</small></td></tr>'; }
			else { $u = $z['semanas_alto']; $f .= '<tr><td>' . $z['nombre'] . '</td><td>' . $u['anio'] . '</td><td>' . $u['semanas'] . '</td><td>' . self::n( $u['mediana'], 1 ) . '</td></tr>'; }
		}
		return $f ? self::sec( 'ano', 'Último año completo en ' . $d['nombre'], $gr ? 'Días de nivel alto, frente a un año normal.' : 'Semanas con nivel alto, frente a un año normal desde 2012.' ) . '<div class="cgem-c s12" style="overflow-x:auto"><table class="cgem-tab"><thead><tr><th>Tipo</th><th>Año</th><th>' . ( $gr ? 'Días altos' : 'Semanas altas' ) . '</th><th>Normal</th>' . ( $gr ? '<th>Máximo</th>' : '' ) . '</tr></thead><tbody>' . $f . '</tbody></table>' . ( $gr ? '<p class="cgem-d" style="margin-top:12px">Solo cuentan los años con datos de al menos el 80 % de los días. El máximo va en granos por m³.</p>' : '' ) . '</div>' : '';
	}

	/* ------------------------------------------------------------ Incrustado */

	private static function incrustado( $r ) {
		$M = self::dato( 'madrid.json' ); $T = self::tipos();
		if ( 'tipo' === $r[0] ) { $d = self::dato( 'madrid/tipo/' . $r[1] . '.json' ); $x = $d; $tit = 'Polen de ' . $T[ $r[1] ]['n'] . ' en Madrid'; }
		elseif ( 'lugar' === $r[0] ) { $d = self::dato( 'ciudad/' . $r[1] . '.json' ); $x = $d ? self::domina( $d ) : null; if ( $x && isset( $d['empatan'] ) && count( $d['empatan'] ) > 1 ) { $x['nombre'] = count( $d['empatan'] ) . ' tipos de polen'; } $tit = 'Polen en ' . ( $d ? $d['nombre'] : '' ) . ' hoy'; }
		else { $d = 'captador' === $r[0] ? self::dato( 'madrid/captador/' . $r[1] . '.json' ) : $M; $x = $d ? self::domina( $d ) : null; $tit = 'Polen en ' . ( $d ? self::en_cap( $d['nombre'] ) : 'Madrid' ) . ' hoy'; }
		if ( ! $d ) { status_header( 503 ); exit; }
		$u = $x ? $x['ultimo'] : null; $f = $u ? $u['fecha'] : $d['fecha_dato'];
		header( 'Content-Type: text/html; charset=utf-8' ); header( 'X-Robots-Tag: noindex' ); header_remove( 'X-Frame-Options' );
		echo '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' . esc_html( $tit ) . '</title><style>' . file_get_contents( __DIR__ . '/inc/estilo.css' ) . 'body{margin:0;padding:10px 10px 44px;background:#fff;font-family:system-ui,sans-serif}.cgem{background:none!important;padding:0!important;margin:0!important;min-height:0!important}.pie{position:fixed;left:0;right:0;bottom:0;background:#0c2133;color:#fff;font-size:13px;line-height:34px;padding:0 12px;white-space:nowrap;overflow:hidden}.pie a{color:#fff}</style></head><body><div class="cgem"><div class="cgem-c cgem-negro"><p class="cgem-t">' . $tit . '</p><p class="cgem-v cgem-g">' . ( $u && ( ! isset( $u['granos_m3'] ) || $u['granos_m3'] > 0 ) ? ( 'tipo' === $r[0] ? self::n( $u['granos_m3'], 1 ) . '<span> granos/m³</span>' : $x['nombre'] ) : 'Sin polen' ) . '</p><p class="cgem-l">' . ( $u && $u['nivel'] && ! isset( $u['granos_m3'] ) ? 'Nivel ' . $u['nivel'] : ( $u && $u['nivel'] && $u['granos_m3'] > 0 ? 'Nivel ' . $u['nivel'] . ': ' . self::granos( $u['granos_m3'] ) . ' por m³' : '' ) ) . '</p>' . ( $u && $u['nivel'] ? self::barra( $u['nivel'] ) : '' ) . '<p class="cgem-d cgem-pie">Medido el ' . self::fe( $f, true ) . '.</p></div></div><div class="pie">Datos: ' . ( 'lugar' === $r[0] ? esc_html( $d['fuente']['red'] ) : 'Red Palinocam' ) . ' · <a target="_top" href="' . esc_url( self::url_de( $r ) ) . '"><b>Ver en calentamientoglobal.es</b></a></div></body></html>';
		exit;
	}

	/* ------------------------------------------------------------ SEO */

	private static function url_de( $r ) {
		$T = self::tipos();
		if ( 'hub' === $r[0] ) { return self::u(); }
		if ( 'ciudad' === $r[0] ) { return self::u( 'madrid/' ); }
		if ( 'lugar' === $r[0] ) { return self::u( $r[1] . '/' ); }
		return self::u( 'madrid/' . ( 'tipo' === $r[0] ? $T[ $r[1] ]['slug'] : self::slug_cap( $r[1] ) ) . '/' );
	}
	private static function nuestra() { $r = self::ruta(); return $r && '404' !== $r[0] && ! is_404() ? $r : null; }

	public static function titulo( $t ) { try { return self::titulo_( $t ); } catch ( \Throwable $e ) { return $t; } }
	private static function titulo_( $t ) {
		$r = self::nuestra(); if ( ! $r ) { return $t; }
		$T = self::tipos();
		if ( 'hub' === $r[0] ) { return 'Polen en España hoy: niveles por ciudad y previsión'; }
		if ( 'ciudad' === $r[0] ) { return 'Polen en Madrid hoy: niveles por tipo y previsión'; }
		if ( 'tipo' === $r[0] ) { return 'Polen de ' . $T[ $r[1] ]['n'] . ' en Madrid' . ( self::con_escala( $r[1] ) ? ': nivel hoy y meses' : ': cuándo hay y cuánto' ); }
		if ( 'lugar' === $r[0] ) { $d = self::dato( 'ciudad/' . $r[1] . '.json' ); return 'Polen en ' . ( $d ? $d['nombre'] : 'España' ) . ' hoy: niveles por tipo y calendario'; }
		$d = self::dato( 'madrid/captador/' . $r[1] . '.json' );
		return 'Polen en ' . ( $d ? self::en_cap( $d['nombre'] ) : 'Madrid' ) . ' hoy: niveles por tipo';
	}

	public static function descripcion( $s ) { try { return self::descripcion_( $s ); } catch ( \Throwable $e ) { return $s; } }
	private static function descripcion_( $s ) {
		$r = self::nuestra(); if ( ! $r ) { return $s; }
		$M = self::dato( 'madrid.json' ); $T = self::tipos(); if ( ! $M ) { return $s; }
		if ( 'hub' === $r[0] ) { $x = self::frase_dom( $M, ' en Madrid' ) . ' Mapa, calendario y qué es cada tipo de polen.'; }
		elseif ( 'ciudad' === $r[0] ) { $x = self::frase_dom( $M, '' ) . ' Previsión, 25 tipos y diez captadores.'; }
		elseif ( 'tipo' === $r[0] ) {
			$d = self::dato( 'madrid/tipo/' . $r[1] . '.json' ); if ( ! $d ) { return $s; }
			$u = $d['ultimo']; $x = self::may( $T[ $r[1] ]['n'] ) . ' en Madrid, ' . self::fe( $u['fecha'] ) . ': ' . ( $u['granos_m3'] > 0 ? ( $u['nivel'] ? 'nivel ' . $u['nivel'] . ', ' : '' ) . self::granos( $u['granos_m3'] ) . ' por m³' : 'sin polen' ) . '. Época fuerte: ' . self::meses( $d['meses_fuertes'] ) . '. Día a día y año a año.';
		} elseif ( 'lugar' === $r[0] ) { $d = self::dato( 'ciudad/' . $r[1] . '.json' ); if ( ! $d ) { return $s; } $x = self::frase_lugar( $d ) . ' Calendario y año a año.';
		} else { $d = self::dato( 'madrid/captador/' . $r[1] . '.json' ); if ( ! $d ) { return $s; } $x = self::frase_dom( $d, '' ) . ' Los 25 tipos medidos en ' . self::en_cap( $d['nombre'] ) . '.'; }
		return wp_strip_all_tags( $x );
	}

	public static function canonica( $u ) { $r = self::nuestra(); return $r ? self::url_de( $r ) : $u; }

	/** Los catorce tipos sin escala no se indexan: aportan poco por sí solos. */
	public static function robots_meta( $a ) { try { return self::robots_meta_( $a ); } catch ( \Throwable $e ) { return $a; } }
	private static function robots_meta_( $a ) {
		$r = self::nuestra();
		if ( $r && 'hub' !== $r[0] && ! self::dato( 'madrid.json' ) ) { return $a; }
		if ( $r && 'tipo' === $r[0] && ! self::con_escala( $r[1] ) ) { $a = (array) $a; unset( $a['noindex'] ); $a['index'] = 'noindex'; $a['follow'] = 'follow'; }
		return $a;
	}

	public static function fuera_de_rankmath( $u, $tipo = '', $o = null ) { return is_array( $u ) && isset( $u['loc'] ) && untrailingslashit( $u['loc'] ) === untrailingslashit( self::u() ) ? false : $u; }

	public static function robots_txt( $t, $pub = true ) { return $pub && self::publica() && false === strpos( $t, 'sitemap-polen.xml' ) ? rtrim( $t ) . "\nSitemap: " . home_url( '/sitemap-polen.xml' ) . "\n" : $t; }

	public static function sitemap() {
		$p = isset( $_SERVER['REQUEST_URI'] ) ? (string) wp_parse_url( wp_unslash( $_SERVER['REQUEST_URI'] ), PHP_URL_PATH ) : '';
		if ( '/sitemap-polen.xml' !== $p ) { return; }
		$M = self::publica() ? self::dato( 'madrid.json' ) : null;
		if ( ! $M || ! self::escala() ) { status_header( 404 ); nocache_headers(); exit; }
		$P = self::dato( 'prevision/madrid.json' ); $L = array();
		$dia = self::prevs() && $P ? max( $M['fecha_dato'], $P['pasada_ecmwf'] ) : $M['fecha_dato'];
		$L[ self::u() ] = $dia; $L[ self::u( 'madrid/' ) ] = $dia;
		foreach ( $M['tipos'] as $z ) { if ( self::con_escala( $z['tipo'] ) ) { $L[ self::url_de( array( 'tipo', $z['tipo'] ) ) ] = self::prev( $z['tipo'] ) ? $dia : $z['ultimo']['fecha']; } }
		$I = self::dato( 'index.json' ); foreach ( $I['ciudades'] as $c ) { if ( isset( $c['slug'] ) && 'madrid' !== $c['slug'] ) { $L[ self::u( $c['slug'] . '/' ) ] = $c['fecha_dato']; } }
		foreach ( $M['captadores'] as $c ) { $L[ self::url_de( array( 'captador', $c['slug'] ) ) ] = $c['fecha_dato']; }
		status_header( 200 ); header( 'Content-Type: application/xml; charset=utf-8' ); header( 'X-Robots-Tag: noindex' );
		echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n" . '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">';
		foreach ( $L as $u => $d ) { echo '<url><loc>' . esc_url( $u ) . '</loc><lastmod>' . esc_html( $d ) . '</lastmod></url>'; }
		echo '</urlset>';
		exit;
	}

	public static function jsonld() { try { return self::jsonld_(); } catch ( \Throwable $e ) { return; } }
	private static function jsonld_() {
		$r = self::nuestra(); $M = $r ? self::dato( 'madrid.json' ) : null;
		if ( ! $M ) { return; }
		$u = self::url_de( $r ); $m = array( array( 'Polen en España', self::u() ) );
		if ( ! in_array( $r[0], array( 'hub', 'lugar' ), true ) ) { $m[] = array( 'Madrid', self::u( 'madrid/' ) ); }
		if ( in_array( $r[0], array( 'tipo', 'captador', 'lugar' ), true ) ) { $m[] = array( preg_replace( '/:.*$/', '', self::titulo( '' ) ), $u ); }
		$F = array( $M['generado'], '2010-01-01/' . $M['fecha_dato'], 'Comunidad de Madrid, España', $M['fuente']['url'], 'madrid.csv', 'https://creativecommons.org/licenses/by/4.0/' );
		if ( 'lugar' === $r[0] ) { $d = self::dato( 'ciudad/' . $r[1] . '.json' ); if ( ! $d ) { return; } $F = array( $d['generado'], $d['desde'] . '-01-01/' . $d['fecha_dato'], $d['nombre'] . ', España', $d['fuente']['url'], 'ciudad/' . $d['slug'] . '.csv', 0 === strpos( $d['fuente']['licencia'], 'CC BY' ) ? $F[5] : 'https://www.zaragoza.es/sede/portal/aviso-legal' ); }
		$G = array(
			array( '@type' => 'Dataset', '@id' => $u . '#datos', 'name' => preg_replace( '/:.*$/', '', self::titulo( '' ) ), 'description' => self::descripcion( '' ), 'url' => $u, 'dateModified' => $F[0], 'temporalCoverage' => $F[1], 'spatialCoverage' => $F[2], 'license' => $F[5], 'isBasedOn' => $F[3], 'creator' => array( '@type' => 'Organization', 'name' => 'calentamientoglobal.es', 'url' => home_url( '/' ) ), 'variableMeasured' => 'Polen en el aire', 'distribution' => array( array( '@type' => 'DataDownload', 'encodingFormat' => 'text/csv', 'contentUrl' => self::BASE . $F[4] ) ) ),
			array( '@type' => 'BreadcrumbList', 'itemListElement' => array_map( function ( $i, $x ) { return array( '@type' => 'ListItem', 'position' => $i + 1, 'name' => $x[0], 'item' => $x[1] ); }, array_keys( $m ), $m ) ),
		);
		echo '<script type="application/ld+json">' . wp_json_encode( array( '@context' => 'https://schema.org', '@graph' => $G ), JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES ) . '</script>' . "\n";
	}

	/** Preguntas en datos estructurados y botones de «Llévate los datos». */
	public static function js() {
		$r = self::nuestra(); if ( ! $r ) { return; }
		if ( self::$faq ) {
			$q = array(); foreach ( self::$faq as $a => $b ) { $q[] = array( '@type' => 'Question', 'name' => $a, 'acceptedAnswer' => array( '@type' => 'Answer', 'text' => $b ) ); }
			echo '<script type="application/ld+json">' . wp_json_encode( array( '@context' => 'https://schema.org', '@type' => 'FAQPage', 'mainEntity' => $q ), JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES ) . '</script>';
		}
		echo '<script>document.querySelectorAll(".cgem-grf").forEach(function(e){e.scrollLeft=e.scrollWidth})</script>';
		?>
<script>(function(){function ev(n,f){var p={herramienta:'polen',pagina_herramienta:location.pathname};if(f)p.formato=f;if(window.gtag)gtag('event',n,p);else{window.dataLayer=window.dataLayer||[];(function(){dataLayer.push(arguments)})('event',n,p)}}
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.cgem [data-cgp]');if(!b)return;ev(b.dataset.cgp,b.dataset.f);if(!b.dataset.c)return;var t=b.textContent,ok=function(){b.textContent='Copiado';setTimeout(function(){b.textContent=t},2000)},viejo=function(){var a=document.createElement('textarea');a.value=b.dataset.c;document.body.appendChild(a);a.select();try{document.execCommand('copy');ok()}catch(x){}a.remove()};if(navigator.clipboard)navigator.clipboard.writeText(b.dataset.c).then(ok,viejo);else viejo()});})();</script>
		<?php
	}
}
CG_Polen::init();
