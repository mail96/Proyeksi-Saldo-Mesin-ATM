<?php

namespace Tests\Feature;

use App\Services\ApiService;
use GuzzleHttp\Psr7\Response as GuzzleResponse;
use Illuminate\Http\Client\Response;
use Tests\TestCase;

class DashboardAnalyticsTest extends TestCase
{
    public function test_dashboard_displays_refresh_time_status_chart_and_history_link(): void
    {
        $api = $this->mock(ApiService::class);
        $api->shouldReceive('getPredictions')->once()->andReturn([
            'count' => 1,
            'last_updated' => '2026-10-26 13:44:00',
            'data' => [
                [
                    'tid' => 'ATM-01',
                    'prediksi_hari' => 2,
                    'prediksi_hari_model' => 4,
                    'sisa_pagu' => 125000,
                    'prediksi_at' => '2026-10-26 13:44:00',
                    'proj_30d_refill_count' => 6,
                    'proj_30d_next_refill_date' => '2026-10-28',
                    'proj_30d_total_lmb' => 21000,
                ],
            ],
        ]);
        $api->shouldReceive('getSpikeAlerts')->once()->with(3)->andReturn(
            new Response(new GuzzleResponse(
                200,
                ['Content-Type' => 'application/json'],
                json_encode([
                    'forecast_days' => 3,
                    'source_data_stale' => false,
                    'source_last_updated' => '2026-10-26',
                    'calendar' => [
                        [
                            'date' => '2026-10-27',
                            'event_labels' => ['Tanggal gajian'],
                        ],
                    ],
                    'alerts' => [
                        [
                            'tid' => 'ATM-01',
                            'date' => '2026-10-27',
                            'risk_level' => 'Sedang',
                            'event_labels' => ['Tanggal gajian'],
                            'uplift_ratio' => 1.7,
                            'uplift_percent' => 70,
                            'historical_event_periods' => 4,
                            'evidence_strength' => 'Rendah',
                        ],
                        [
                            'tid' => 'ATM-02',
                            'date' => '2026-10-28',
                            'risk_level' => 'Tinggi',
                            'event_labels' => ['Akhir pekan'],
                            'uplift_ratio' => 2.2,
                            'uplift_percent' => 120,
                            'historical_event_periods' => 6,
                            'evidence_strength' => 'Lebih kuat',
                        ],
                    ],
                ], JSON_THROW_ON_ERROR),
            )),
        );

        $response = $this->get('/');

        $response->assertOk()
            ->assertSee('26 Oktober 2026, 13:44')
            ->assertSee('WIB')
            ->assertSee('statusChart')
            ->assertSee('Peringatan Potensi Lonjakan')
            ->assertSee('ATM-01')
            ->assertSee('1,7×')
            ->assertSee('previousPage')
            ->assertSee('nextPage')
            ->assertSee('Menampilkan maksimal 50')
            ->assertSee('const pageSize = 50;')
            ->assertSee('spikePreviousPage')
            ->assertSee('spikeNextPage')
            ->assertSee('spikeRiskFilter')
            ->assertSee('Indikasi Tinggi')
            ->assertSee('Indikasi Sedang')
            ->assertSee('Menampilkan maksimal 50 dari 2 indikasi')
            ->assertSee('data-risk-level="Sedang"', false)
            ->assertSee('data-risk-level="Tinggi"', false)
            ->assertSee('Potensi Lonjakan')
            ->assertSee('Lembar')
            ->assertSee('dari 4 hari (efek lonjakan)')
            ->assertSee('const spikePageSize = 50;')
            ->assertSee('Proyeksi 30 Hari')
            ->assertSee('6× refill')
            ->assertSee('/api/atm/ATM-01/history')
            ->assertSee('/api/atm/ATM-01/projection');
    }

    public function test_projection_route_proxies_30d_projection_to_backend(): void
    {
        $api = $this->mock(ApiService::class);
        $api->shouldReceive('getProjection30d')
            ->once()
            ->with('ATM-01', 30)
            ->andReturn(new Response(new GuzzleResponse(
                200,
                ['Content-Type' => 'application/json'],
                json_encode([
                    'tid' => 'ATM-01',
                    'projection_days' => 30,
                    'refill_count' => 6,
                    'schedule' => [],
                ], JSON_THROW_ON_ERROR),
            )));

        $this->getJson('/api/atm/ATM-01/projection?days=30')
            ->assertOk()
            ->assertJsonPath('refill_count', 6);
    }

    public function test_history_route_proxies_balance_history_to_backend(): void
    {
        $api = $this->mock(ApiService::class);
        $api->shouldReceive('getBalanceHistory')
            ->once()
            ->with('ATM-01', 7)
            ->andReturn(new Response(new GuzzleResponse(
                200,
                ['Content-Type' => 'application/json'],
                json_encode([
                    'tid' => 'ATM-01',
                    'days' => 7,
                    'count' => 1,
                    'data' => [
                        [
                            'tanggal' => '2026-10-26',
                            'total_lmb' => 125000,
                        ],
                    ],
                ], JSON_THROW_ON_ERROR),
            )));

        $this->getJson('/api/atm/ATM-01/history?days=7')
            ->assertOk()
            ->assertJsonPath('data.0.total_lmb', 125000);
    }
}
