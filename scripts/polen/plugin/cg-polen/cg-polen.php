<?php
/**
 * Plugin Name: CG · Polen
 * Description: Polen en España: hub /polen/, página de ciudad, una por captador y una por tipo. Datos vivos de GitHub Pages pintados en el servidor.
 * Version: 1.0.0
 * Author: calentamientoglobal.es
 *
 * Cómo se publica: al activarlo crea la página «Polen en España hoy» (slug «polen») EN BORRADOR. Mientras sea
 * borrador, solo ven estas páginas quienes pueden editarla. Al publicar esa página se abren todas, con su sitemap.
 */
if ( ! defined( 'ABSPATH' ) ) { exit; }

final class CG_Polen {
	const V    = '1.0.0';
	const BASE = 'https://davidbebow.github.io/temperaturas-mar-espana/polen/';
	const TTL  = 1800;
	const MES  = array( 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre' );
	const DIA  = array( 'domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado' );
	const COL  = array( 'sin polen' => '#c9c9cf', 'bajo' => '#1a8749', 'moderado' => '#f2b705', 'alto' => '#cb181d', '' => '#c9c9cf' );
	const TXT  = array( 'sin polen' => '#1d1d1f', 'bajo' => '#fff', 'moderado' => '#1d1d1f', 'alto' => '#fff', '' => '#1d1d1f' );
	const CIUDAD = array( 'ALER', 'AYTM', 'FACF' );
	const MEDIDAS = array( 'madrid', 'avila', 'burgos', 'leon', 'palencia', 'salamanca', 'segovia', 'soria', 'valladolid', 'zamora', 'alava', 'guipuzcoa', 'bizkaia', 'zaragoza' );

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
		if ( isset( $_GET['embed'] ) && ! is_404() && in_array( $r[0], array( 'ciudad', 'tipo', 'captador' ), true ) ) { self::incrustado( $r ); }
	}

	public static function sin_redireccion( $u ) { return get_query_var( 'cg_polen' ) ? false : $u; }

	/* ------------------------------------------------------------ Datos */

	/** JSON de Pages con caché de 30 minutos y copia de la última lectura buena. */
	private static function dato( $f ) {
		if ( array_key_exists( $f, self::$cache ) ) { return self::$cache[ $f ]; }
		$k = 'cgpol_' . md5( $f );
		$d = get_transient( $k );
		if ( ! is_array( $d ) ) {
			$r = wp_remote_get( self::BASE . $f, array( 'timeout' => 6 ) );
			$d = ( ! is_wp_error( $r ) && 200 === (int) wp_remote_retrieve_response_code( $r ) ) ? json_decode( wp_remote_retrieve_body( $r ), true ) : null;
			if ( is_array( $d ) && ! empty( $d['generado'] ) ) {
				set_transient( $k, $d, self::TTL );
				update_option( $k . '_ok', $d, false );
			} else {
				$d = get_option( $k . '_ok' );
				$d = is_array( $d ) ? $d : null;
				if ( $d ) { set_transient( $k, $d, 300 ); }
			}
		}
		return self::$cache[ $f ] = $d;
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
		$o .= '<div class="cgem-vivo"><span></span>Última medición: ' . self::fe( $fecha, true ) . '</div><h1 class="cgem-h1 n" style="max-width:20ch"><span>' . $sp . '</span>' . $h1 . '</h1><p class="cgem-entr">' . $frase . '</p><nav class="cgem-nav" aria-label="En esta página">';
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

	private static function reutilizar( $titulo, $url, $embed = true ) {
		$hoy  = wp_date( 'Y-m-d' );
		$cita = 'CalentamientoGlobal.es (' . substr( $hoy, 0, 4 ) . '). ' . $titulo . ', con datos de la Red Palinocam, Comunidad de Madrid. ' . $url . ' · consultado el ' . self::fe( $hoy, true ) . ' · CC BY 4.0';
		$cod  = '<iframe src="' . $url . '?embed=1" width="100%" height="420" style="border:0" loading="lazy" title="' . $titulo . ' · calentamientoglobal.es"></iframe><p style="font:13px/1.4 sans-serif;margin:6px 0 0">Gráfico: <a href="' . $url . '">' . $titulo . ' · CalentamientoGlobal.es</a> · datos Red Palinocam · CC BY 4.0</p>';
		return self::sec( 'reutilizar', 'Llévate los datos', 'Puedes usarlos en tu web o en tu trabajo. Solo pedimos que cites la fuente.' ) . '<div class="cgem-c s12"><div class="cgem-re"><a href="' . self::BASE . 'madrid.csv" download data-cgp="descarga_datos" data-f="csv">Descargar CSV</a>'
			. ( $embed ? '<button type="button" data-cgp="insertar_copiado" data-c="' . esc_attr( $cod ) . '">Copiar código para insertar</button>' : '' )
			. '<button type="button" data-cgp="cita_copiada" data-c="' . esc_attr( $cita ) . '">Copiar cita</button></div><p class="cgem-d" style="margin-top:12px">El CSV trae las mediciones de los diez captadores de Madrid de los dos últimos años.</p></div>';
	}

	const FU = '<p class="cgem-fu">Mediciones: Red Palinocam, Comunidad de Madrid (CC BY 4.0). Tiempo previsto: ECMWF (CC BY 4.0). Tiempo medido: AEMET. Sobre las plantas: «Aerobiología y polinosis en Castilla y León» (Junta de Castilla y León), informes de la Red Palinocam y SEAIC. Esta página informa del polen en el aire y no sustituye al consejo de un alergólogo.</p>';

	/** Un año día a día: la línea de la temporada, la franja habitual y el corte de nivel alto. */
	private static function grafico( $d, $k ) {
		$e = self::escala(); $alto = self::con_escala( $k ) ? $e[ $k ]['alto_por_encima_de'] : 0;
		$s = array(); foreach ( $d['serie'] as $x ) { $s[ $x[0] ] = $x[1]; }
		$f = array_keys( $s ); $fin = end( $f ); $n = 365; $t0 = strtotime( $fin . ' 12:00:00 UTC' ) - ( $n - 1 ) * 86400;
		$W = 1100; $H = 330; $B = 290; $mx = max( 20, $alto * 1.2 ); $P = array();
		for ( $i = 0; $i < $n; $i++ ) {
			$t = $t0 + $i * 86400; $j = min( 364, (int) gmdate( 'z', $t ) - ( gmdate( 'L', $t ) && (int) gmdate( 'z', $t ) > 58 ? 1 : 0 ) );
			$v = isset( $s[ gmdate( 'Y-m-d', $t ) ] ) ? $s[ gmdate( 'Y-m-d', $t ) ] : null; $c = $d['costumbre_dia_del_anio'][ $j ];
			$P[] = array( $t, $v, $c ); $mx = max( $mx, (float) $v, $c ? $c[2] : 0 );
		}
		$x = function ( $i ) use ( $W, $n ) { return round( 56 + $i * ( $W - 76 ) / ( $n - 1 ) ); };
		$y = function ( $v ) use ( $B, $mx ) { return round( $B - ( $B - 20 ) * log( 1 + $v ) / log( 1 + $mx * 1.1 ) ); };
		$up = array(); $dn = array(); $l = ''; $pen = false; $mes = '';
		foreach ( $P as $i => $q ) {
			if ( $q[2] ) { $up[] = $x( $i ) . ',' . $y( $q[2][2] ); array_unshift( $dn, $x( $i ) . ',' . $y( $q[2][0] ) ); }
			if ( null === $q[1] ) { $pen = false; } else { $l .= ( $pen ? 'L' : 'M' ) . $x( $i ) . ',' . $y( $q[1] ); $pen = true; }
			if ( 15 === (int) gmdate( 'j', $q[0] ) ) { $mes .= '<text x="' . $x( $i ) . '" y="' . ( $H - 12 ) . '" font-size="15" text-anchor="middle">' . substr( self::MES[ gmdate( 'n', $q[0] ) - 1 ], 0, 3 ) . '</text>'; }
		}
		$o = '<div class="cgem-grf"><svg class="cgem-gr" viewBox="0 0 ' . $W . ' ' . $H . '" role="img" aria-label="' . $d['nombre'] . ' en Madrid, día a día, en los últimos doce meses, frente a lo habitual"><path d="M' . implode( 'L', array_merge( $up, $dn ) ) . 'Z" fill="#cfe3f7"/>';
		if ( $alto ) { $o .= '<line x1="56" x2="' . ( $W - 20 ) . '" y1="' . $y( $alto ) . '" y2="' . $y( $alto ) . '" stroke="#cb181d" stroke-dasharray="6 5"/>'; }
		$o .= '<path d="' . $l . '" fill="none" stroke="#1d1d1f" stroke-width="2.2" stroke-linejoin="round"/>';
		$pr = 999;
		foreach ( array( 0, 10, 50, 200, 1000, 5000 ) as $v ) { if ( $v <= $mx && $pr - $y( $v ) > 18 ) { $o .= '<text x="48" y="' . ( $y( $v ) + 5 ) . '" font-size="15" text-anchor="end">' . self::n( $v ) . '</text>'; $pr = $y( $v ); } }
		return $o . $mes . '</svg></div><div class="cgem-ley" style="color:#3a3a3f"><span><i style="background:#1d1d1f"></i>Últimos 12 meses</span><span><i style="background:#cfe3f7;height:12px"></i>Lo habitual (la mitad central de los días, desde 2010)</span>' . ( $alto ? '<span><i style="background:#cb181d"></i>Nivel alto: más de ' . $alto . '</span>' : '' ) . '</div><p class="cgem-d">Granos por m³. La escala vertical se comprime hacia arriba para que se vean los días bajos.</p>';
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
		if ( ! $h ) { $h = '<header class="cgem-cab"><h1 class="cgem-h1 n">Polen en España hoy</h1><p class="cgem-entr">Ahora mismo no podemos leer los datos. Vuelve a intentarlo en unos minutos.</p></header>'; }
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
		$u = $x['ultimo'];
		return '<p class="cgem-t">' . $t . '</p><p class="cgem-v cgem-g">' . $x['nombre'] . '</p><p class="cgem-l">' . ( $u['nivel'] ? 'Nivel ' . $u['nivel'] . ': ' : '' ) . self::granos( $u['granos_m3'] ) . ' por m³</p>' . ( $u['nivel'] ? self::barra( $u['nivel'] ) : '' ) . '<p class="cgem-d cgem-pie">' . $pie . '</p>' . $bt;
	}

	private static function pag_hub() {
		$M = self::dato( 'madrid.json' );
		if ( ! $M || ! self::escala() || ! self::dato( 'tipos.json' ) ) { return ''; }
		$d = self::domina( $M ); $niv = $d ? (string) $d['ultimo']['nivel'] : 'sin polen'; $mes = (int) wp_date( 'n' ); $T = self::tipos(); $F = self::dato( 'tipos.json' ); $ahora = array();
		foreach ( $F['tipos'] as $k => $z ) { if ( self::con_escala( $k ) && in_array( $mes, $z['meses_fuertes'], true ) && max( $z['calendario'] ) > 0 ) { $ahora[] = $T[ $k ]['n']; } }
		$fr = self::frase_dom( $M, ' en Madrid' ) . ( $ahora ? ' En ' . self::MES[ $mes - 1 ] . ' está allí la época fuerte de ' . ( count( $ahora ) > 1 && strpos( implode( '', $ahora ), ' y ' ) ? preg_replace( '/, ([^,]+)$/', ', y de $1', implode( ', ', $ahora ) ) : self::lista( $ahora ) ) . '.' : '' );
		$h  = self::cab( $M['fecha_dato'], 'Polen en España hoy', 'Niveles por ciudad y previsión', $fr, array( 'mapa' => 'El mapa', 'tipos' => 'Tipos de polen', 'calendario' => 'Calendario', 'ano' => self::anio_rotulo(), 'escala' => 'La escala', 'preguntas' => 'Preguntas' ) );
		$h .= '<div class="cgem-m"><div class="cgem-c cgem-negro s7">' . self::negro( $M, 'Madrid', 'Medido el ' . self::fe( $M['fecha_dato'] ) . '.', '<a class="cgem-bt" style="margin-top:14px" href="' . self::u( 'madrid/' ) . '">Ver el polen en Madrid</a>' ) . '</div><div class="cgem-c cgem-azul s5">' . self::azul( 'Previsión experimental. Su acierto está en la página de Madrid.' ) . '</div></div>';
		$svg = preg_replace_callback( '/<path data-p="([^"]+)"/', function ( $m ) use ( $niv ) {
			$c = 'madrid' === $m[1] ? self::COL[ $niv ] : ( in_array( $m[1], self::MEDIDAS, true ) ? '#0058b0' : ( in_array( $m[1], array( 'las-palmas', 'tenerife' ), true ) ? '#dcdce2' : '#cfe3f7' ) );
			return '<path fill="' . $c . '"';
		}, file_get_contents( __DIR__ . '/inc/mapa.svg' ) );
		$h .= self::sec( 'mapa', 'Dónde se mide y dónde se calcula', 'En 14 ciudades hay un captador con datos abiertos. De momento tenemos conectada Madrid; las demás van entrando.' )
			. '<div class="cgem-c s12"><div class="cgem-mapa2">' . $svg . '<div class="cgem-ley2"><span><i style="background:' . self::COL[ $niv ] . '"></i><span><b><a href="' . self::u( 'madrid/' ) . '" style="color:inherit">Madrid: ' . ( 'sin polen' === $niv || ! $niv ? 'sin polen' : 'nivel ' . $niv ) . '</a></b><em>Medido el ' . self::fe( $M['fecha_dato'] ) . '</em></span></span><span><i style="background:#0058b0"></i><span><b>Con medición abierta</b><em>Zaragoza, Bilbao, San Sebastián, Vitoria y las nueve capitales de Castilla y León</em></span></span><span><i style="background:#cfe3f7"></i><span><b>Solo modelo</b><em>El programa europeo Copernicus, sin captador abierto que lo confirme. Ceuta y Melilla están aquí</em></span></span><span><i style="background:#dcdce2"></i><span><b>Sin dato</b><em>Canarias queda fuera del modelo europeo</em></span></span></div></div></div>';
		$h .= self::fichas();
		$h .= self::sec( 'calendario', 'Qué polen toca cada mes', 'El nivel habitual en Madrid en el momento fuerte de cada mes, con las mediciones desde 2010.' ) . self::calendario();
		$h .= self::anio() . self::tabla_escala();
		$h .= self::faq( array(
			'¿Qué polen da más alergia en España?' => 'El de las gramíneas, según la Sociedad Española de Alergología (SEAIC). En el sur pesa mucho el del olivo y en la costa mediterránea, el de la parietaria. En invierno manda el ciprés.',
			'¿Qué diferencia hay entre medir y calcular?' => 'Un captador aspira aire y un técnico cuenta los granos: eso es una medición. Un modelo calcula cuánto polen debería haber según la vegetación y el tiempo. En Madrid lo hemos comparado y el modelo europeo se queda muy corto: no señaló ninguno de los días de nivel alto de gramíneas de 2025 y 2026.',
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
				$con .= '<div class="cgem-c s4"><p class="cgem-t">' . $z['nombre'] . '</p><p class="cgem-v cgem-md">' . self::n( $u['granos_m3'], 1 ) . '<span> granos/m³</span></p>' . self::ni( $u['nivel'] ) . '<p class="cgem-d">' . self::fe( $u['fecha'] ) . ( ! empty( $u['tendencia'] ) && 'estable' !== $u['tendencia'] ? ' · ' . $u['tendencia'] : '' ) . '</p><p class="cgem-d cgem-pie"><a href="' . $url . '" style="color:#b23a10;font-weight:600;text-decoration:none">Ver ' . $T[ $z['tipo'] ]['n'] . ' →</a></p></div>';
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

	/* ------------------------------------------------------------ Incrustado */

	private static function incrustado( $r ) {
		$M = self::dato( 'madrid.json' ); $T = self::tipos();
		if ( 'tipo' === $r[0] ) { $d = self::dato( 'madrid/tipo/' . $r[1] . '.json' ); $x = $d; $tit = 'Polen de ' . $T[ $r[1] ]['n'] . ' en Madrid'; }
		else { $d = 'captador' === $r[0] ? self::dato( 'madrid/captador/' . $r[1] . '.json' ) : $M; $x = $d ? self::domina( $d ) : null; $tit = 'Polen en ' . ( $d ? self::en_cap( $d['nombre'] ) : 'Madrid' ) . ' hoy'; }
		if ( ! $d ) { status_header( 503 ); exit; }
		$u = $x ? $x['ultimo'] : null; $f = $u ? $u['fecha'] : $d['fecha_dato'];
		header( 'Content-Type: text/html; charset=utf-8' ); header( 'X-Robots-Tag: noindex' ); header_remove( 'X-Frame-Options' );
		echo '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' . esc_html( $tit ) . '</title><style>' . file_get_contents( __DIR__ . '/inc/estilo.css' ) . 'body{margin:0;padding:10px 10px 44px;background:#fff;font-family:system-ui,sans-serif}.cgem{background:none!important;padding:0!important;margin:0!important;min-height:0!important}.pie{position:fixed;left:0;right:0;bottom:0;background:#0c2133;color:#fff;font-size:13px;line-height:34px;padding:0 12px;white-space:nowrap;overflow:hidden}.pie a{color:#fff}</style></head><body><div class="cgem"><div class="cgem-c cgem-negro"><p class="cgem-t">' . $tit . '</p><p class="cgem-v cgem-g">' . ( $u && $u['granos_m3'] > 0 ? ( 'tipo' === $r[0] ? self::n( $u['granos_m3'], 1 ) . '<span> granos/m³</span>' : $x['nombre'] ) : 'Sin polen' ) . '</p><p class="cgem-l">' . ( $u && $u['nivel'] && $u['granos_m3'] > 0 ? 'Nivel ' . $u['nivel'] . ': ' . self::granos( $u['granos_m3'] ) . ' por m³' : '' ) . '</p>' . ( $u && $u['nivel'] ? self::barra( $u['nivel'] ) : '' ) . '<p class="cgem-d cgem-pie">Medido el ' . self::fe( $f, true ) . '.</p></div></div><div class="pie">Datos: Red Palinocam · <a target="_top" href="' . esc_url( self::url_de( $r ) ) . '"><b>Ver en calentamientoglobal.es</b></a></div></body></html>';
		exit;
	}

	/* ------------------------------------------------------------ SEO */

	private static function url_de( $r ) {
		$T = self::tipos();
		if ( 'hub' === $r[0] ) { return self::u(); }
		if ( 'ciudad' === $r[0] ) { return self::u( 'madrid/' ); }
		return self::u( 'madrid/' . ( 'tipo' === $r[0] ? $T[ $r[1] ]['slug'] : self::slug_cap( $r[1] ) ) . '/' );
	}
	private static function nuestra() { $r = self::ruta(); return $r && '404' !== $r[0] && ! is_404() ? $r : null; }

	public static function titulo( $t ) {
		$r = self::nuestra(); if ( ! $r ) { return $t; }
		$T = self::tipos();
		if ( 'hub' === $r[0] ) { return 'Polen en España hoy: niveles por ciudad y previsión'; }
		if ( 'ciudad' === $r[0] ) { return 'Polen en Madrid hoy: niveles por tipo y previsión'; }
		if ( 'tipo' === $r[0] ) { return 'Polen de ' . $T[ $r[1] ]['n'] . ' en Madrid' . ( self::con_escala( $r[1] ) ? ': nivel hoy y meses' : ': cuándo hay y cuánto' ); }
		$d = self::dato( 'madrid/captador/' . $r[1] . '.json' );
		return 'Polen en ' . ( $d ? self::en_cap( $d['nombre'] ) : 'Madrid' ) . ' hoy: niveles por tipo';
	}

	public static function descripcion( $s ) {
		$r = self::nuestra(); if ( ! $r ) { return $s; }
		$M = self::dato( 'madrid.json' ); $T = self::tipos(); if ( ! $M ) { return $s; }
		if ( 'hub' === $r[0] ) { $x = self::frase_dom( $M, ' en Madrid' ) . ' Mapa, calendario y qué es cada tipo de polen.'; }
		elseif ( 'ciudad' === $r[0] ) { $x = self::frase_dom( $M, '' ) . ' Previsión, 25 tipos y diez captadores.'; }
		elseif ( 'tipo' === $r[0] ) {
			$d = self::dato( 'madrid/tipo/' . $r[1] . '.json' ); if ( ! $d ) { return $s; }
			$u = $d['ultimo']; $x = self::may( $T[ $r[1] ]['n'] ) . ' en Madrid, ' . self::fe( $u['fecha'] ) . ': ' . ( $u['granos_m3'] > 0 ? ( $u['nivel'] ? 'nivel ' . $u['nivel'] . ', ' : '' ) . self::granos( $u['granos_m3'] ) . ' por m³' : 'sin polen' ) . '. Época fuerte: ' . self::meses( $d['meses_fuertes'] ) . '. Día a día y año a año.';
		} else { $d = self::dato( 'madrid/captador/' . $r[1] . '.json' ); if ( ! $d ) { return $s; } $x = self::frase_dom( $d, '' ) . ' Los 25 tipos medidos en ' . self::en_cap( $d['nombre'] ) . '.'; }
		return wp_strip_all_tags( $x );
	}

	public static function canonica( $u ) { $r = self::nuestra(); return $r ? self::url_de( $r ) : $u; }

	/** Los catorce tipos sin escala no se indexan: aportan poco por sí solos. */
	public static function robots_meta( $a ) {
		$r = self::nuestra();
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
		foreach ( $M['captadores'] as $c ) { $L[ self::url_de( array( 'captador', $c['slug'] ) ) ] = $c['fecha_dato']; }
		status_header( 200 ); header( 'Content-Type: application/xml; charset=utf-8' ); header( 'X-Robots-Tag: noindex' );
		echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n" . '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">';
		foreach ( $L as $u => $d ) { echo '<url><loc>' . esc_url( $u ) . '</loc><lastmod>' . esc_html( $d ) . '</lastmod></url>'; }
		echo '</urlset>';
		exit;
	}

	public static function jsonld() {
		$r = self::nuestra(); $M = $r ? self::dato( 'madrid.json' ) : null;
		if ( ! $M ) { return; }
		$u = self::url_de( $r ); $m = array( array( 'Polen en España', self::u() ) );
		if ( 'hub' !== $r[0] ) { $m[] = array( 'Madrid', self::u( 'madrid/' ) ); }
		if ( in_array( $r[0], array( 'tipo', 'captador' ), true ) ) { $m[] = array( preg_replace( '/:.*$/', '', self::titulo( '' ) ), $u ); }
		$G = array(
			array( '@type' => 'Dataset', '@id' => $u . '#datos', 'name' => preg_replace( '/:.*$/', '', self::titulo( '' ) ), 'description' => self::descripcion( '' ), 'url' => $u, 'dateModified' => $M['generado'], 'temporalCoverage' => '2010-01-01/' . $M['fecha_dato'], 'spatialCoverage' => 'Comunidad de Madrid, España', 'license' => 'https://creativecommons.org/licenses/by/4.0/', 'isBasedOn' => $M['fuente']['url'], 'creator' => array( '@type' => 'Organization', 'name' => 'calentamientoglobal.es', 'url' => home_url( '/' ) ), 'variableMeasured' => 'Granos de polen por metro cúbico de aire', 'distribution' => array( array( '@type' => 'DataDownload', 'encodingFormat' => 'text/csv', 'contentUrl' => self::BASE . 'madrid.csv' ) ) ),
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
		?>
<script>(function(){function ev(n,f){var p={herramienta:'polen',pagina_herramienta:location.pathname};if(f)p.formato=f;if(window.gtag)gtag('event',n,p);else{window.dataLayer=window.dataLayer||[];(function(){dataLayer.push(arguments)})('event',n,p)}}
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.cgem [data-cgp]');if(!b)return;ev(b.dataset.cgp,b.dataset.f);if(!b.dataset.c)return;var t=b.textContent,ok=function(){b.textContent='Copiado';setTimeout(function(){b.textContent=t},2000)},viejo=function(){var a=document.createElement('textarea');a.value=b.dataset.c;document.body.appendChild(a);a.select();try{document.execCommand('copy');ok()}catch(x){}a.remove()};if(navigator.clipboard)navigator.clipboard.writeText(b.dataset.c).then(ok,viejo);else viejo()});})();</script>
		<?php
	}
}
CG_Polen::init();
