<?php

namespace App\Services;

use Illuminate\Http\Client\Response;
use Illuminate\Support\Facades\Http;

class ApiService
{
    protected $baseUrl = 'http://127.0.0.1:8001';

    public function getPredictions(): array
    {
        $response = Http::get($this->baseUrl.'/api/predictions');

        return $response->successful() ? $response->json() : [];
    }

    public function getSpikeAlerts(int $days = 3): Response
    {
        return Http::connectTimeout(5)->timeout(30)->get(
            $this->baseUrl.'/api/spike-alerts',
            ['days' => $days],
        );
    }

    public function getPredictionByTid(string $tid): array
    {
        $response = Http::get($this->baseUrl.'/api/predictions/'.$tid);

        return $response->successful() ? $response->json() : [];
    }

    public function getBalanceHistory(string $tid, int $days = 7): Response
    {
        return Http::timeout(10)->get(
            $this->baseUrl.'/api/predictions/'.rawurlencode($tid).'/history',
            ['days' => $days],
        );
    }

    public function getProjection30d(string $tid, int $days = 30): Response
    {
        return Http::timeout(15)->get(
            $this->baseUrl.'/api/predictions/'.rawurlencode($tid).'/projection',
            ['days' => $days],
        );
    }
}
