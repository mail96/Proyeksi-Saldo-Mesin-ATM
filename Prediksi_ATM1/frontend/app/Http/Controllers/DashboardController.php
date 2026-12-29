<?php

namespace App\Http\Controllers;

use App\Services\ApiService;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

class DashboardController extends Controller
{
    protected $api;

    public function __construct(ApiService $api)
    {
        $this->api = $api;
    }

    public function index()
    {
        try {
            $prediction = $this->api->getPredictions();
        } catch (\Exception $e) {
            $prediction = [
                'count' => 0,
                'data' => [],
                'error' => 'Backend API tidak dapat dijangkau. Pastikan FastAPI berjalan di port 8001.',
            ];
        }

        try {
            $spikeResponse = $this->api->getSpikeAlerts(3);
            $spikeAlerts = $spikeResponse->successful() && is_array($spikeResponse->json())
                ? $spikeResponse->json()
                : [
                    'error' => $spikeResponse->json('detail')
                        ?? 'Analisis lonjakan tidak dapat dimuat dari backend.',
                    'calendar' => [],
                    'alerts' => [],
                ];
        } catch (ConnectionException $exception) {
            report($exception);
            $spikeAlerts = [
                'error' => 'Backend API tidak dapat dijangkau untuk analisis lonjakan.',
                'calendar' => [],
                'alerts' => [],
            ];
        }

        $lastUpdated = $prediction['last_updated'] ?? null;

        return view('dashboard', compact('prediction', 'lastUpdated', 'spikeAlerts'));
    }

    public function history(Request $request, string $tid): JsonResponse
    {
        $validated = $request->validate([
            'days' => ['sometimes', 'integer', 'min:1', 'max:30'],
        ]);

        try {
            $response = $this->api->getBalanceHistory($tid, (int) ($validated['days'] ?? 7));
        } catch (ConnectionException $exception) {
            report($exception);

            return response()->json([
                'message' => 'Backend API tidak dapat dijangkau untuk mengambil riwayat saldo.',
            ], 502);
        }

        if (! $response->successful()) {
            return response()->json([
                'message' => $response->json('detail') ?? 'Riwayat saldo ATM tidak dapat dimuat.',
            ], $response->status() === 404 ? 404 : 502);
        }

        $history = $response->json();
        if (! is_array($history)) {
            return response()->json([
                'message' => 'Backend API mengembalikan data riwayat dengan format yang tidak valid.',
            ], 502);
        }

        return response()->json($history);
    }

    public function projection(Request $request, string $tid): JsonResponse
    {
        $validated = $request->validate([
            'days' => ['sometimes', 'integer', 'min:1', 'max:90'],
        ]);

        try {
            $response = $this->api->getProjection30d($tid, (int) ($validated['days'] ?? 30));
        } catch (ConnectionException $exception) {
            report($exception);

            return response()->json([
                'message' => 'Backend API tidak dapat dijangkau untuk mengambil proyeksi 30 hari.',
            ], 502);
        }

        if (! $response->successful()) {
            return response()->json([
                'message' => $response->json('detail') ?? 'Proyeksi 30 hari ATM tidak dapat dimuat.',
            ], $response->status() === 404 ? 404 : 502);
        }

        $projection = $response->json();
        if (! is_array($projection)) {
            return response()->json([
                'message' => 'Backend API mengembalikan data proyeksi dengan format yang tidak valid.',
            ], 502);
        }

        return response()->json($projection);
    }
}
