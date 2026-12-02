<?php
/**
 * Säkerhetstelemetri. Se docs/telemetry.md.
 *
 * @package KrokedilDemoPayments
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * Skriver säkerhetshändelser som JSON-rader till filen i konstanten KDP_SECURITY_LOG.
 */
class KDP_Security_Events {

	/**
	 * Skriver en händelse. Gör ingenting om KDP_SECURITY_LOG inte är satt.
	 *
	 * @param string               $event    Händelsens namn, till exempel return_received.
	 * @param int                  $order_id Order-ID.
	 * @param array<string, mixed> $fields   Extra fält.
	 * @return void
	 */
	public static function emit( $event, $order_id, $fields = array() ) {
		// Utan konstant ingen logg, så att pluginet aldrig skriver filer där ingen har bett om det.
		$file = defined( 'KDP_SECURITY_LOG' ) ? constant( 'KDP_SECURITY_LOG' ) : '';
		if ( ! is_string( $file ) || '' === $file ) {
			return;
		}

		$base = array(
			// Millisekunder behövs för att se race (flera anrop samtidigt).
			'ts'       => ( new DateTimeImmutable( 'now', new DateTimeZone( 'UTC' ) ) )->format( 'Y-m-d\TH:i:s.v\Z' ),
			'event'    => $event,
			'order_id' => $order_id,
			'client'   => self::client(),
		);

		// Testkörningar skickar X-KDP-Run-Id så att varje scenario går att filtrera fram i loggen.
		$run = self::run_id();
		if ( '' !== $run ) {
			$base['run'] = $run;
		}

		$line = wp_json_encode( array_merge( $base, $fields ) );

		// JSON-kodningen escapar radbrytningar, så ingen kan skapa falska rader (log injection).
		if ( false === $line ) {
			return;
		}

		// LOCK_EX: samtidiga anrop blandar inte ihop raderna. @: ett skrivfel får aldrig stoppa ett köp.
		@file_put_contents( $file, $line . "\n", FILE_APPEND | LOCK_EX ); // phpcs:ignore WordPress.WP.AlternativeFunctions.file_system_operations_file_put_contents, WordPress.PHP.NoSilencedErrors.Discouraged -- Egen loggfil utanför WP_Filesystem, fel ska ignoreras.
	}

	/**
	 * Hash av IP-adressen, så att samma klient känns igen utan att IP-adressen sparas.
	 *
	 * REMOTE_ADDR används i stället för X-Forwarded-For, som vem som helst kan förfalska.
	 *
	 * @return string
	 */
	private static function client() {
		$ip = isset( $_SERVER['REMOTE_ADDR'] ) && is_string( $_SERVER['REMOTE_ADDR'] ) ? sanitize_text_field( wp_unslash( $_SERVER['REMOTE_ADDR'] ) ) : '';
		return substr( hash_hmac( 'sha256', $ip, wp_salt() ), 0, 16 );
	}

	/**
	 * Testkörningens id från headern X-KDP-Run-Id, eller tom sträng. Bara till för testharnesset.
	 *
	 * @return string
	 */
	private static function run_id() {
		if ( ! isset( $_SERVER['HTTP_X_KDP_RUN_ID'] ) || ! is_string( $_SERVER['HTTP_X_KDP_RUN_ID'] ) ) {
			return '';
		}
		return substr( sanitize_text_field( wp_unslash( $_SERVER['HTTP_X_KDP_RUN_ID'] ) ), 0, 64 );
	}
}
