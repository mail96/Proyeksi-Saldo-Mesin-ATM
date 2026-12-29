<!DOCTYPE html>
<html lang="id">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Dashboard Prediksi ATM - PT BGI</title>
    <!-- Tailwind CSS CDN -->
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body {
            font-family: 'Inter', sans-serif;
        }
    </style>
</head>

<body class="bg-gray-100 text-gray-800 min-h-screen">

    <!-- NAVBAR -->
    <nav class="bg-orange-500 text-white shadow-md sticky top-0 z-50">
        <div class="max-w-[1440px] mx-auto px-4 sm:px-6 py-3.5 flex items-center justify-between">
            <div class="flex items-center gap-3">
                <div>
                    <span class="text-lg font-bold text-white tracking-wide">ATM Monitoring & Analytics</span>
                    <span class="text-xs block text-orange-100">PT Bringin Gigantara</span>
                </div>
            </div>
            <div
                class="flex items-center gap-2 text-xs text-white bg-white/15 px-3 py-1.5 rounded-full border border-white/25 backdrop-blur-sm">
                <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                <span>API Realtime Connected</span>
            </div>
        </div>
    </nav>

    <div class="max-w-[1440px] mx-auto px-4 sm:px-6 py-8">

        <!-- HEADER -->
        <div class="mb-8 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
                <h1 class="text-2xl font-bold text-gray-900">Dashboard Prediksi Sisa Saldo Mesin ATM</h1>
                <p class="text-gray-500 text-sm mt-1">
                    Sistem pemantauan kehabisan saldo berbasis Machine Learning (LightGBM / RandomForest).
                </p>
                <p class="text-xs text-gray-500 mt-2" id="lastUpdated">
                    @if($lastUpdated)
                        Data terakhir diperbarui:
                        {{ \Illuminate\Support\Carbon::parse($lastUpdated, 'Asia/Jakarta')->locale('id')->translatedFormat('d F Y, H:i') }}
                        WIB
                    @else
                        Data terakhir diperbarui: belum tersedia
                    @endif
                </p>
            </div>
        </div>

        @php
            $data = $prediction['data'] ?? [];
            $total = $prediction['count'] ?? count($data);

            $statusFromHari = function ($hari) {
                if ($hari === null || $hari === '')
                    return 'aman';
                $h = (int) $hari;
                if ($h <= 1)
                    return 'kritis';
                if ($h <= 3)
                    return 'waspada';
                return 'aman';
            };
            $resolveStatus = function ($row) use ($statusFromHari) {
                $prediksiHari = $row['prediksi_hari'] ?? null;
                if (is_numeric($prediksiHari)) {
                    $status = $statusFromHari((float) $prediksiHari);
                    if ($status === 'kritis')
                        return [
                            'status' => 'kritis',
                            'label' => '🔴 Kritis',
                            'class' => 'bg-red-100 text-red-700 border-red-200'
                        ];
                    if ($status === 'waspada')
                        return [
                            'status' => 'waspada',
                            'label' => '🟠 Waspada',
                            'class' => 'bg-amber-100
                        text-amber-700 border-amber-200'
                        ];
                    return [
                        'status' => 'aman',
                        'label' => '🟢 Aman',
                        'class' => 'bg-emerald-100 text-emerald-700
                        border-emerald-200'
                    ];
                }
                return ['status' => 'unknown', 'label' => 'N/A', 'class' => 'bg-gray-200 text-gray-600 border-gray-300'];
            };

            $kritis = collect($data)->filter(fn($r) => ($resolveStatus)($r)['status'] === 'kritis')->count();
            $waspada = collect($data)->filter(fn($r) => ($resolveStatus)($r)['status'] === 'waspada')->count();
            $aman =
                collect($data)->filter(fn($r) => ($resolveStatus)($r)['status'] === 'aman')->count();
            $unknown = max($total - $kritis - $waspada - $aman, 0);
            $statusChartData = [$kritis, $waspada, $aman, $unknown];

            $rataHari = $total > 0 ? round(collect($data)->avg(fn($r) => $r['prediksi_hari'] ?? 0), 1) : 0;
            $rataPagu = $total > 0 ? round(collect($data)->avg(fn($r) => $r['sisa_pagu'] ?? 0), 0) : 0;

            $spikeByTid = [];
            foreach ($spikeAlerts['alerts'] ?? [] as $alert) {
                $alertTid = (string) ($alert['tid'] ?? '');
                if ($alertTid === '') {
                    continue;
                }
                $existing = $spikeByTid[$alertTid] ?? null;
                $isHigherPriority = !$existing
                    || (($alert['risk_level'] ?? '') === 'Tinggi' && ($existing['risk_level'] ?? '') !== 'Tinggi')
                    || ((float) ($alert['uplift_ratio'] ?? 0) > (float) ($existing['uplift_ratio'] ?? 0));
                if ($isHigherPriority) {
                    $spikeByTid[$alertTid] = $alert;
                }
            }

            $resolveSpike = function ($row) use ($spikeByTid) {
                $tidKey = (string) ($row['tid'] ?? '');
                if (!empty($row['spike_risk_level'])) {
                    $dateLabel = !empty($row['spike_date'])
                        ? \Illuminate\Support\Carbon::parse($row['spike_date'])->locale('id')->translatedFormat('d M')
                        : null;
                    return [
                        'risk_level' => $row['spike_risk_level'],
                        'uplift_ratio' => $row['spike_uplift_ratio'] ?? null,
                        'event_label' => $row['spike_event_label'] ?? 'Lonjakan historis',
                        'date_label' => $dateLabel,
                    ];
                }
                $fallback = $spikeByTid[$tidKey] ?? null;
                if ($fallback) {
                    $dateLabel = !empty($fallback['date'])
                        ? \Illuminate\Support\Carbon::parse($fallback['date'])->locale('id')->translatedFormat('d M')
                        : null;
                    $eventLabels = $fallback['event_labels'] ?? [];
                    return [
                        'risk_level' => $fallback['risk_level'] ?? 'Sedang',
                        'uplift_ratio' => $fallback['uplift_ratio'] ?? null,
                        'event_label' => $fallback['basis_event'] ?? ($eventLabels[0] ?? 'Lonjakan historis'),
                        'date_label' => $dateLabel,
                    ];
                }
                return null;
            };
        @endphp

        <!-- STATUS ANALYTICS -->
        <div class="bg-white rounded-xl p-5 border border-gray-200 shadow-sm mb-8">
            <div class="mb-4">
                <h2 class="text-lg font-bold text-gray-800">Distribusi Status ATM</h2>
                <p class="text-xs text-gray-500 mt-1">Proporsi ATM berdasarkan estimasi sisa saldo.</p>
            </div>
            @if($total > 0)
                <div class="h-64 max-w-xl mx-auto">
                    <canvas id="statusChart" aria-label="Grafik distribusi status ATM" role="img"></canvas>
                </div>
            @else
                <p class="py-10 text-center text-sm text-gray-500">Belum ada data untuk ditampilkan pada grafik.</p>
            @endif
        </div>

        <!-- SUMMARY CARDS -->
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 mb-8">
            <div class="bg-white rounded-xl p-5 border border-gray-200 shadow-sm">
                <p class="text-xs font-medium text-gray-500 uppercase tracking-wider">Total ATM</p>
                <p class="text-3xl font-bold text-gray-800 mt-2">{{ $total }}</p>
            </div>
            <div class="bg-white rounded-xl p-5 border border-gray-200 shadow-sm">
                <p class="text-xs font-medium text-gray-500 uppercase tracking-wider">Rata-rata Sisa Pagu</p>
                <p class="text-2xl font-bold text-gray-800 mt-2">
                    {{ number_format($rataPagu, 0, ',', '.') }}
                    <span class="text-sm font-semibold text-gray-500">Lembar</span>
                </p>
            </div>
            <div class="bg-white rounded-xl p-5 border border-red-200 shadow-sm">
                <p class="text-xs font-medium text-red-600 uppercase tracking-wider">Kritis (≤ 1 Hari)</p>
                <p class="text-3xl font-bold text-red-600 mt-2">{{ $kritis }}</p>
            </div>
            <div class="bg-white rounded-xl p-5 border border-amber-200 shadow-sm">
                <p class="text-xs font-medium text-amber-600 uppercase tracking-wider">Waspada (2-3 Hari)</p>
                <p class="text-3xl font-bold text-amber-600 mt-2">{{ $waspada }}</p>
            </div>
            <div class="bg-white rounded-xl p-5 border border-emerald-200 shadow-sm">
                <p class="text-xs font-medium text-emerald-600 uppercase tracking-wider">Aman (> 3 Hari)</p>
                <p class="text-3xl font-bold text-emerald-600 mt-2">{{ $aman }}</p>
            </div>
        </div>

        @php
            $spikeCalendar = $spikeAlerts['calendar'] ?? [];
            $spikeWarnings = $spikeAlerts['alerts'] ?? [];
            $spikeCoverage = $spikeAlerts['historical_event_coverage'] ?? [];
        @endphp
        <section class="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden mb-8"
            aria-labelledby="spikeAlertsTitle">
            <div class="px-6 py-5 border-b border-gray-200">
                <h2 id="spikeAlertsTitle" class="text-lg font-bold text-gray-800">Peringatan Potensi Lonjakan</h2>
                <p class="mt-1 text-sm text-gray-500">
                    Indikasi untuk 3 hari ke depan berdasarkan pola historis penarikan per ATM dan telah diperhitungkan dalam simulasi estimasi hari habis.
                </p>
            </div>

            @if(!empty($spikeAlerts['error']))
                <div class="m-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
                    role="alert">
                    {{ $spikeAlerts['error'] }}
                </div>
            @else
                @if($spikeAlerts['source_data_stale'] ?? true)
                    <div class="mx-6 mt-5 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
                        role="status">
                        <strong>Data historis sudah lama.</strong>
                        Tanggal data terakhir:
                        {{ $spikeAlerts['source_last_updated'] ?? 'tidak tersedia' }}
                        @if(isset($spikeAlerts['source_data_age_days']))
                            ({{ $spikeAlerts['source_data_age_days'] }} hari lalu).
                        @endif
                        Perbarui data ATM sebelum menggunakan peringatan ini untuk keputusan operasional.
                    </div>
                @endif

                <div class="grid grid-cols-1 md:grid-cols-3 gap-3 p-6 pb-4">
                    @foreach($spikeCalendar as $forecastDay)
                        <div class="rounded-lg border border-gray-200 bg-gray-50 p-4">
                            <p class="font-semibold text-gray-800">
                                {{ \Illuminate\Support\Carbon::parse($forecastDay['date'])->locale('id')->translatedFormat('l, d F Y') }}
                            </p>
                            <div class="mt-2 flex flex-wrap gap-2">
                                @forelse($forecastDay['event_labels'] ?? [] as $eventLabel)
                                    <span class="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-800">
                                        {{ $eventLabel }}
                                    </span>
                                @empty
                                    <span class="text-xs text-gray-500">Tidak ada penanda kalender khusus</span>
                                @endforelse
                            </div>
                        </div>
                    @endforeach
                </div>

                @if(!empty($spikeWarnings))
                    <div class="px-6 pb-6">
                        <h3 class="font-semibold text-gray-800">ATM dengan indikasi historis meningkat</h3>
                        <p class="mt-1 text-xs text-gray-500">
                            Ambang indikasi: median minimal {{ number_format(($spikeAlerts['minimum_uplift_ratio'] ?? 1.5), 1, ',', '.') }}×
                            baseline dan sedikitnya {{ $spikeAlerts['minimum_event_periods'] ?? 4 }} periode kejadian historis.
                        </p>
                        <div class="mt-3 flex justify-end">
                            <label for="spikeRiskFilter" class="sr-only">Filter tingkat indikasi</label>
                            <select id="spikeRiskFilter"
                                class="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500">
                                <option value="all">Semua Indikasi</option>
                                <option value="Tinggi">Indikasi Tinggi</option>
                                <option value="Sedang">Indikasi Sedang</option>
                            </select>
                        </div>
                        <div class="mt-3 overflow-x-auto rounded-lg border border-gray-200">
                            <table class="w-full text-sm text-left text-gray-700">
                                <thead class="bg-gray-50 text-xs uppercase text-gray-600">
                                    <tr>
                                        <th class="px-4 py-3">TID</th>
                                        <th class="px-4 py-3">Tanggal</th>
                                        <th class="px-4 py-3">Konteks kalender</th>
                                        <th class="px-4 py-3 text-right">Median historis (Lembar)</th>
                                        <th class="px-4 py-3 text-center">Bukti</th>
                                        <th class="px-4 py-3 text-center">Indikasi</th>
                                    </tr>
                                </thead>
                                <tbody class="divide-y divide-gray-200" id="spikeTableBody">
                                    @foreach($spikeWarnings as $warning)
                                        @php
                                            $riskClass = ($warning['risk_level'] ?? '') === 'Tinggi'
                                                ? 'bg-red-100 text-red-800 border-red-200'
                                                : 'bg-amber-100 text-amber-800 border-amber-200';
                                        @endphp
                                        <tr data-risk-level="{{ $warning['risk_level'] ?? 'Indikasi' }}">
                                            <td class="px-4 py-3 font-mono font-semibold whitespace-nowrap">{{ $warning['tid'] }}</td>
                                            <td class="px-4 py-3 whitespace-nowrap">
                                                {{ \Illuminate\Support\Carbon::parse($warning['date'])->locale('id')->translatedFormat('d M Y') }}
                                            </td>
                                            <td class="px-4 py-3">
                                                {{ implode(', ', $warning['event_labels'] ?? []) }}
                                                <span class="block text-xs text-gray-500">Pola acuan: {{ $warning['basis_event'] ?? '-' }}</span>
                                            </td>
                                            <td class="px-4 py-3 text-right tabular-nums whitespace-nowrap">
                                                {{ number_format($warning['event_median_lmb'] ?? 0, 0, ',', '.') }}
                                                <span class="block text-xs text-gray-500">
                                                    baseline {{ number_format($warning['baseline_median_lmb'] ?? 0, 0, ',', '.') }}
                                                    · {{ number_format($warning['uplift_ratio'] ?? 0, 1, ',', '.') }}×
                                                </span>
                                            </td>
                                            <td class="px-4 py-3 text-center whitespace-nowrap">
                                                {{ $warning['historical_event_periods'] ?? 0 }} periode
                                                <span class="block text-xs text-gray-500">bukti {{ strtolower($warning['evidence_strength'] ?? 'rendah') }}</span>
                                            </td>
                                            <td class="px-4 py-3 text-center whitespace-nowrap">
                                                <span class="inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-semibold {{ $riskClass }}">
                                                    {{ $warning['risk_level'] ?? 'Indikasi' }}
                                                </span>
                                            </td>
                                        </tr>
                                    @endforeach
                                </tbody>
                            </table>
                        </div>
                        <div class="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                            <span id="spikeRowCount" class="text-xs text-gray-500" aria-live="polite">
                                Menampilkan maksimal 50 dari {{ count($spikeWarnings) }} indikasi
                            </span>
                            <div class="flex items-center justify-between gap-3">
                                <span id="spikePageInfo" class="text-xs text-gray-500" aria-live="polite"></span>
                                <div class="flex items-center gap-2">
                                    <button id="spikePreviousPage" type="button"
                                        class="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-50">
                                        Sebelumnya
                                    </button>
                                    <button id="spikeNextPage" type="button"
                                        class="rounded-lg border border-blue-700 bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50">
                                        Berikutnya
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                @else
                    <div class="mx-6 mb-5 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
                        Belum ada ATM yang memenuhi ambang indikasi berdasarkan histori yang tersedia.
                        Ini bukan jaminan bahwa lonjakan tidak akan terjadi.
                    </div>
                @endif

                <div class="border-t border-gray-200 bg-gray-50 px-6 py-4">
                    <p class="text-xs text-gray-600">
                        {{ $spikeAlerts['interpretation'] ?? 'Analisis membandingkan median penarikan harian (selisih_lmb) pada hari kejadian terhadap hari biasa; pengisian ulang kas (refill) telah dipisahkan.' }}
                        Kalender libur:
                        {{ $spikeAlerts['holiday_calendar_source'] ?? 'daftar lokal/cache' }}
                    </p>
                    @if(!empty($spikeCoverage))
                        <details class="mt-2 text-xs text-gray-600">
                            <summary class="cursor-pointer font-medium">Lihat cakupan histori kalender</summary>
                            <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                                @foreach($spikeCoverage as $coverage)
                                    <span>
                                        {{ $coverage['label'] }}:
                                        {{ $coverage['historical_event_periods'] }} periode
                                    </span>
                                @endforeach
                            </div>
                        </details>
                    @endif
                </div>
            @endif
        </section>

        <!-- TABEL DATA -->
        <div class="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
            <div
                class="px-6 py-4 border-b border-gray-200 flex flex-col sm:flex-row items-center justify-between gap-4">
                <div>
                    <h2 class="text-lg font-bold text-gray-800">Daftar Prediksi Habis Saldo ATM</h2>
                    <p class="text-xs text-gray-500">Rata-rata estimasi sisa waktu: <span
                            class="text-blue-600 font-bold">{{ $rataHari }} hari</span></p>
                </div>
                <div class="flex flex-wrap items-center gap-3 w-full sm:w-auto">
                    <input type="text" id="searchInput" placeholder="Cari TID..."
                        class="bg-gray-50 border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-800 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 w-full sm:w-44"
                        onkeyup="filterTable()">
                    <select id="filterStatus"
                        class="bg-gray-50 border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        onchange="filterTable()">
                        <option value="all">Semua Status</option>
                        <option value="kritis">🔴 Kritis</option>
                        <option value="waspada">🟠 Waspada</option>
                        <option value="aman">🟢 Aman</option>
                    </select>
                    <select id="filterSpike"
                        class="bg-gray-50 border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        onchange="filterTable()">
                        <option value="all">Semua Lonjakan</option>
                        <option value="spike">Ada Lonjakan</option>
                        <option value="normal">Normal</option>
                    </select>
                </div>
            </div>

            @if(empty($data))
                <div class="py-16 text-center text-gray-500">
                    <p class="font-medium text-lg">Data prediksi belum tersedia.</p>
                    <p class="text-xs mt-1">Jalankan <code
                            class="bg-gray-200 px-2 py-1 rounded text-blue-600">python scripts/predict_realtime.py</code>
                        pada backend.</p>
                </div>
            @else
                <div class="overflow-x-auto">
                    <table class="w-full text-sm text-left text-gray-700" id="predictionTable">
                        <thead class="bg-gray-50 text-gray-600 text-xs uppercase tracking-wider border-b border-gray-200">
                            <tr>
                                <th class="px-3 py-3 whitespace-nowrap">#</th>
                                <th class="px-3 py-3 whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(1)">TID ↕
                                </th>
                                <th class="px-3 py-3 whitespace-nowrap">Timestamp Updated</th>
                                <th class="px-3 py-3 text-right whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(3)">
                                    Total LMB ↕
                                    <span class="block text-[10px] font-normal normal-case tracking-normal text-gray-400">Lembar</span>
                                </th>
                                <th class="px-3 py-3 text-right whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(4)">
                                    Pagu Existing ↕
                                    <span class="block text-[10px] font-normal normal-case tracking-normal text-gray-400">Lembar</span>
                                </th>
                                <th class="px-3 py-3 text-right whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(5)">
                                    Sisa Pagu ↕
                                    <span class="block text-[10px] font-normal normal-case tracking-normal text-gray-400">Lembar</span>
                                </th>
                                <th class="px-3 py-3 text-right whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(6)">
                                    Ratas Harian ↕
                                    <span class="block text-[10px] font-normal normal-case tracking-normal text-gray-400">Lembar/hari</span>
                                </th>
                                <th class="px-3 py-3 text-right whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(7)">
                                    Prediksi Hari ↕</th>
                                <th class="px-3 py-3 text-center whitespace-nowrap cursor-pointer hover:text-blue-600" onclick="sortTable(8)">
                                    Tanggal Habis ↕</th>
                                <th class="px-3 py-3 text-center whitespace-nowrap">Status</th>
                                <th class="px-3 py-3 text-center whitespace-nowrap">Potensi Lonjakan</th>
                                <th class="px-3 py-3 text-center whitespace-nowrap">
                                    Proyeksi 30 Hari
                                    <span class="block text-[10px] font-normal normal-case tracking-normal text-gray-400">Refill &lt; 30% pagu</span>
                                </th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-gray-200" id="tableBody">
                            @foreach($data as $i => $row)
                                @php
                                    $statusMeta = ($resolveStatus)($row);
                                    $status = $statusMeta['status'];
                                    $hari = $row['prediksi_hari'] ?? null;
                                    $hariModel = $row['prediksi_hari_model'] ?? null;
                                    $spikeMeta = ($resolveSpike)($row);
                                    $projRefillCount = $row['proj_30d_refill_count'] ?? null;
                                    $projNextRefill = $row['proj_30d_next_refill_date'] ?? null;
                                    $bgClass = $status === 'kritis' ? 'bg-red-50/50' : ($status === 'waspada' ? 'bg-amber-50/50'
                                        : '');
                                @endphp
                                <tr class="hover:bg-blue-50/50 transition cursor-pointer {{ $bgClass }}"
                                    data-status="{{ $status }}"
                                    data-spike="{{ $spikeMeta ? 'spike' : 'normal' }}"
                                    data-history-url="{{ route('atm.history', ['tid' => (string) ($row['tid'] ?? '-')]) }}"
                                    data-projection-url="{{ route('atm.projection', ['tid' => (string) ($row['tid'] ?? '-')]) }}"
                                    aria-label="Lihat riwayat dan proyeksi 30 hari TID {{ $row['tid'] ?? '-' }}" tabindex="0">
                                    <td class="px-3 py-3 text-gray-400 tabular-nums whitespace-nowrap">{{ $i + 1 }}</td>
                                    <td class="px-3 py-3 font-mono font-bold text-blue-700 whitespace-nowrap">
                                        <span class="border-b border-dotted border-blue-400">{{ $row['tid'] ?? '-' }}</span>
                                    </td>
                                    <td class="px-3 py-3 text-xs text-gray-600 tabular-nums whitespace-nowrap">{{ $row['updated'] ?? '-' }}</td>
                                    <td class="px-3 py-3 text-right tabular-nums whitespace-nowrap">
                                        {{ isset($row['total_lmb']) ? number_format($row['total_lmb'], 0, ',', '.') : '-' }}
                                    </td>
                                    <td class="px-3 py-3 text-right tabular-nums whitespace-nowrap">
                                        {{ isset($row['pagu_existing']) ? number_format($row['pagu_existing'], 0, ',', '.') : '-' }}
                                    </td>
                                    <td class="px-3 py-3 text-right font-semibold text-gray-900 tabular-nums whitespace-nowrap">
                                        {{ isset($row['sisa_pagu']) ? number_format($row['sisa_pagu'], 0, ',', '.') : '-' }}
                                    </td>
                                    <td class="px-3 py-3 text-right text-gray-600 tabular-nums whitespace-nowrap">
                                        {{ isset($row['ratas_harian']) ? number_format($row['ratas_harian'], 0, ',', '.') : '-' }}
                                    </td>
                                    <td
                                        class="px-3 py-3 text-right font-bold tabular-nums whitespace-nowrap {{ $hari <= 1 ? 'text-red-600' : ($hari <= 3 ? 'text-amber-600' : 'text-emerald-600') }}">
                                        {{ $hari !== null ? $hari . ' Hari' : '-' }}
                                        @if(is_numeric($hariModel) && is_numeric($hari) && (int) $hariModel > (int) $hari)
                                            <span class="block text-[11px] font-normal text-amber-700 whitespace-nowrap">
                                                dari {{ (int) $hariModel }} hari (efek lonjakan)
                                            </span>
                                        @endif
                                    </td>
                                    <td class="px-3 py-3 text-center text-gray-800 tabular-nums whitespace-nowrap">{{ $row['tanggal_habis'] ?? '-' }}</td>
                                    <td class="px-3 py-3 text-center whitespace-nowrap">
                                        <span
                                            class="inline-flex items-center gap-1 whitespace-nowrap px-2.5 py-1 rounded-full text-xs font-semibold border {{ $statusMeta['class'] }}">
                                            {{ $statusMeta['label'] }}
                                        </span>
                                    </td>
                                    <td class="px-3 py-3 text-center whitespace-nowrap">
                                        @if($spikeMeta)
                                            @php
                                                $spikeBadgeClass = ($spikeMeta['risk_level'] ?? '') === 'Tinggi'
                                                    ? 'bg-red-100 text-red-800 border-red-200'
                                                    : 'bg-amber-100 text-amber-800 border-amber-200';
                                            @endphp
                                            <span class="inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold {{ $spikeBadgeClass }}">
                                                {{ $spikeMeta['risk_level'] }}
                                                @if($spikeMeta['uplift_ratio'] !== null)
                                                    · {{ number_format((float) $spikeMeta['uplift_ratio'], 1, ',', '.') }}×
                                                @endif
                                            </span>
                                            <span class="block text-[11px] text-gray-500 mt-0.5 whitespace-nowrap">
                                                {{ $spikeMeta['event_label'] }}{{ $spikeMeta['date_label'] ? ' · ' . $spikeMeta['date_label'] : '' }}
                                            </span>
                                        @else
                                            <span class="text-xs text-gray-400">Normal</span>
                                        @endif
                                    </td>
                                    <td class="px-3 py-3 text-center whitespace-nowrap">
                                        @if(is_numeric($projRefillCount) && (int) $projRefillCount > 0)
                                            <span class="inline-flex items-center whitespace-nowrap rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">
                                                {{ (int) $projRefillCount }}× refill
                                            </span>
                                            @if($projNextRefill)
                                                <span class="block text-[11px] text-gray-500 mt-0.5 whitespace-nowrap">
                                                    Berikutnya: {{ \Illuminate\Support\Carbon::parse($projNextRefill)->locale('id')->translatedFormat('d M') }}
                                                </span>
                                            @endif
                                        @elseif(is_numeric($projRefillCount))
                                            <span class="text-xs text-gray-500">Aman 30 hari</span>
                                        @else
                                            <span class="text-xs text-gray-400">-</span>
                                        @endif
                                    </td>
                                </tr>
                            @endforeach
                        </tbody>
                    </table>
                </div>

                <div
                    class="px-6 py-3 bg-gray-50 border-t border-gray-200 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <span id="rowCount" class="text-xs text-gray-500" aria-live="polite">
                        Menampilkan maksimal 50 dari {{ count($data) }} ATM
                    </span>
                    <div class="flex items-center justify-between gap-3">
                        <span id="pageInfo" class="text-xs text-gray-500" aria-live="polite"></span>
                        <div class="flex items-center gap-2">
                            <button id="previousPage" type="button"
                                class="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-50">
                                Sebelumnya
                            </button>
                            <button id="nextPage" type="button"
                                class="rounded-lg border border-blue-700 bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50">
                                Berikutnya
                            </button>
                        </div>
                    </div>
                </div>
            @endif
        </div>
    </div>

    <!-- BALANCE HISTORY & 30D PROJECTION MODAL -->
    <div id="historyModal" class="fixed inset-0 z-[60] hidden items-center justify-center bg-gray-900/60 p-4"
        role="dialog" aria-modal="true" aria-labelledby="historyTitle">
        <section class="w-full max-w-4xl max-h-[90vh] flex flex-col rounded-xl bg-white shadow-2xl overflow-hidden">
            <div class="flex items-start justify-between border-b border-gray-200 px-6 py-4">
                <div>
                    <h2 id="historyTitle" class="text-lg font-bold text-gray-900">Detail Riwayat &amp; Proyeksi 30 Hari</h2>
                    <p id="historySubtitle" class="mt-1 text-sm text-gray-500"></p>
                </div>
                <button id="closeHistory" type="button"
                    class="rounded-lg px-3 py-1 text-2xl leading-none text-gray-500 hover:bg-gray-100 hover:text-gray-800"
                    aria-label="Tutup detail ATM">&times;</button>
            </div>
            <div class="border-b border-gray-200 bg-gray-50 px-6 flex gap-4">
                <button id="tabBtnHistory" type="button"
                    class="py-3 text-sm font-semibold border-b-2 border-orange-500 text-orange-600">
                    Riwayat 7 Hari
                </button>
                <button id="tabBtnProjection" type="button"
                    class="py-3 text-sm font-semibold border-b-2 border-transparent text-gray-500 hover:text-gray-800">
                    Proyeksi 30 Hari (Refill &lt; 30%)
                </button>
            </div>
            <div class="p-6 overflow-y-auto flex-1">
                <div id="tabPanelHistory">
                    <div id="historyMessage" class="mb-3 text-sm text-gray-500" aria-live="polite"></div>
                    <div class="h-72">
                        <canvas id="balanceHistoryChart" aria-label="Grafik riwayat saldo ATM" role="img"></canvas>
                    </div>
                </div>
                <div id="tabPanelProjection" class="hidden">
                    <div id="projectionMessage" class="mb-4 text-sm text-gray-500" aria-live="polite"></div>
                    <div id="projectionSummary" class="hidden grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
                        <div class="rounded-lg border border-blue-200 bg-blue-50/70 p-3">
                            <p class="text-xs text-blue-700 font-medium">Perkiraan Refill (30 Hari)</p>
                            <p id="projRefillCount" class="text-xl font-bold text-blue-900 mt-1">-</p>
                            <p id="projThresholdInfo" class="text-[11px] text-blue-700 mt-0.5"></p>
                        </div>
                        <div class="rounded-lg border border-gray-200 bg-gray-50 p-3">
                            <p class="text-xs text-gray-600 font-medium">Est. Kebutuhan 30 Hari</p>
                            <p id="projTotalWithdrawal" class="text-xl font-bold text-gray-900 mt-1">-</p>
                            <p id="projPaguInfo" class="text-[11px] text-gray-500 mt-0.5"></p>
                        </div>
                        <div class="rounded-lg border border-amber-200 bg-amber-50/70 p-3">
                            <p class="text-xs text-amber-800 font-medium">Jadwal Perkiraan Refill</p>
                            <p id="projRefillDates" class="text-xs font-semibold text-amber-900 mt-1 leading-relaxed">-</p>
                        </div>
                    </div>
                    <div id="projectionTableWrap" class="hidden overflow-x-auto rounded-lg border border-gray-200">
                        <table class="w-full text-xs text-left text-gray-700">
                            <thead class="bg-gray-50 text-[11px] uppercase text-gray-600">
                                <tr>
                                    <th class="px-3 py-2.5 text-center">Hari</th>
                                    <th class="px-3 py-2.5">Tanggal</th>
                                    <th class="px-3 py-2.5">Keterangan</th>
                                    <th class="px-3 py-2.5 text-right">Sisa Awal</th>
                                    <th class="px-3 py-2.5 text-center">Refill (&lt;30%)</th>
                                    <th class="px-3 py-2.5 text-right">Est. Tarikan</th>
                                    <th class="px-3 py-2.5 text-right">Sisa Akhir</th>
                                </tr>
                            </thead>
                            <tbody id="projectionTableBody" class="divide-y divide-gray-200"></tbody>
                        </table>
                    </div>
                </div>
            </div>
        </section>
    </div>

    <script>
        const statusChartCanvas = document.getElementById('statusChart');
        if (statusChartCanvas) {
            new Chart(statusChartCanvas, {
                type: 'doughnut',
                data: {
                    labels: ['Kritis', 'Waspada', 'Aman', 'Tidak diketahui'],
                    datasets: [{
                        data: @json($statusChartData),
                        backgroundColor: ['#dc2626', '#f59e0b', '#10b981', '#9ca3af'],
                        borderWidth: 0
                    }]
                },
                options: {
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'bottom'
                        }
                    }
                }
            });
        }

        const historyModal = document.getElementById('historyModal');
        const historyMessage = document.getElementById('historyMessage');
        const historySubtitle = document.getElementById('historySubtitle');
        const historyCanvas = document.getElementById('balanceHistoryChart');
        const tabBtnHistory = document.getElementById('tabBtnHistory');
        const tabBtnProjection = document.getElementById('tabBtnProjection');
        const tabPanelHistory = document.getElementById('tabPanelHistory');
        const tabPanelProjection = document.getElementById('tabPanelProjection');
        const projectionMessage = document.getElementById('projectionMessage');
        const projectionSummary = document.getElementById('projectionSummary');
        const projectionTableWrap = document.getElementById('projectionTableWrap');
        const projectionTableBody = document.getElementById('projectionTableBody');
        let balanceHistoryChart = null;
        let lastFocusedRow = null;

        function switchDetailTab(tabName) {
            const isHistory = tabName === 'history';
            tabPanelHistory.classList.toggle('hidden', !isHistory);
            tabPanelProjection.classList.toggle('hidden', isHistory);
            tabBtnHistory.classList.toggle('border-orange-500', isHistory);
            tabBtnHistory.classList.toggle('text-orange-600', isHistory);
            tabBtnHistory.classList.toggle('border-transparent', !isHistory);
            tabBtnHistory.classList.toggle('text-gray-500', !isHistory);
            tabBtnProjection.classList.toggle('border-orange-500', !isHistory);
            tabBtnProjection.classList.toggle('text-orange-600', !isHistory);
            tabBtnProjection.classList.toggle('border-transparent', isHistory);
            tabBtnProjection.classList.toggle('text-gray-500', isHistory);
        }

        tabBtnHistory?.addEventListener('click', () => switchDetailTab('history'));
        tabBtnProjection?.addEventListener('click', () => switchDetailTab('projection'));

        async function loadProjectionDetail(projectionUrl) {
            projectionMessage.textContent = 'Memuat proyeksi 30 hari ke depan...';
            projectionSummary.classList.add('hidden');
            projectionTableWrap.classList.add('hidden');
            projectionTableBody.innerHTML = '';

            if (!projectionUrl) {
                projectionMessage.textContent = 'Endpoint proyeksi 30 hari tidak tersedia.';
                return;
            }

            try {
                const response = await fetch(`${projectionUrl}?days=30`, {
                    headers: { Accept: 'application/json' }
                });
                const result = await response.json();
                if (!response.ok) {
                    throw new Error(result.message || 'Proyeksi 30 hari tidak dapat dimuat.');
                }

                if (!result.schedule?.length) {
                    projectionMessage.textContent = 'Data ratas harian atau pagu belum mencukupi untuk simulasi proyeksi 30 hari.';
                    return;
                }

                const fmt = value => new Intl.NumberFormat('id-ID').format(value ?? 0);
                const fmtDate = iso => {
                    const d = new Date(`${iso}T00:00:00`);
                    return Number.isNaN(d.getTime())
                        ? iso
                        : d.toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' });
                };

                projectionMessage.textContent =
                    `Simulasi ${result.projection_days} hari mulai setelah snapshot ${fmtDate(result.snapshot_date)} (konsumsi dasar ${fmt(result.ratas_harian)} lmb/hari).`;
                document.getElementById('projRefillCount').textContent = `${result.refill_count}× refill`;
                document.getElementById('projThresholdInfo').textContent =
                    `Ambang batas < 30% pagu (< ${fmt(result.refill_threshold_lmb)} lmb)`;
                document.getElementById('projTotalWithdrawal').textContent = `${fmt(result.total_projected_withdrawal)} Lembar`;
                document.getElementById('projPaguInfo').textContent =
                    `Pagu penuh ${fmt(result.pagu_existing)} lmb · Sisa awal ${fmt(result.initial_sisa_pagu)} lmb`;
                document.getElementById('projRefillDates').textContent = result.refill_dates?.length
                    ? result.refill_dates.map(fmtDate).join(', ')
                    : 'Tidak perlu refill dalam 30 hari';

                result.schedule.forEach(item => {
                    const tr = document.createElement('tr');
                    if (item.is_refill) {
                        tr.className = 'bg-blue-50/60 font-medium';
                    }

                    const ratioLabel = item.uplift_ratio
                        ? ` (${new Intl.NumberFormat('id-ID', { minimumFractionDigits: 1, maximumFractionDigits: 2 }).format(item.uplift_ratio)}×)`
                        : '';
                    const eventText = item.primary_event
                        ? `${item.primary_event}${ratioLabel}`
                        : (item.event_labels?.length ? item.event_labels.join(', ') : 'Hari biasa');

                    const refillBadge = item.is_refill
                        ? `<span class="inline-block rounded-full bg-blue-100 text-blue-800 border border-blue-200 px-2 py-0.5 text-[11px] font-semibold">Refill +${fmt(item.refill_amount)}</span>`
                        : '<span class="text-gray-400">-</span>';

                    const withdrawalClass = item.uplift_ratio
                        ? (item.uplift_ratio < 1 ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold')
                        : '';

                    tr.innerHTML = `
                        <td class="px-3 py-2 text-center tabular-nums">${item.day}</td>
                        <td class="px-3 py-2 whitespace-nowrap tabular-nums">${fmtDate(item.date)}</td>
                        <td class="px-3 py-2">${eventText}</td>
                        <td class="px-3 py-2 text-right tabular-nums">${fmt(item.start_balance)}</td>
                        <td class="px-3 py-2 text-center whitespace-nowrap">${refillBadge}</td>
                        <td class="px-3 py-2 text-right tabular-nums ${withdrawalClass}">${fmt(item.projected_withdrawal)}</td>
                        <td class="px-3 py-2 text-right tabular-nums font-semibold">${fmt(item.end_balance)}</td>
                    `;
                    projectionTableBody.appendChild(tr);
                });

                projectionSummary.classList.remove('hidden');
                projectionTableWrap.classList.remove('hidden');
            } catch (error) {
                projectionMessage.textContent = error.message || 'Terjadi kesalahan saat memuat proyeksi 30 hari.';
            }
        }

        async function openHistory(row) {
            lastFocusedRow = row;
            const tid = row.querySelector('td:nth-child(2)')?.textContent.trim() ?? '';
            historySubtitle.textContent = `TID ${tid} · Riwayat 7 hari & proyeksi 30 hari (satuan lembar)`;
            historyMessage.textContent = 'Memuat riwayat penarikan...';
            switchDetailTab('history');
            historyModal.classList.remove('hidden');
            historyModal.classList.add('flex');
            document.getElementById('closeHistory').focus();

            loadProjectionDetail(row.dataset.projectionUrl);

            if (balanceHistoryChart) {
                balanceHistoryChart.destroy();
                balanceHistoryChart = null;
            }

            try {
                const response = await fetch(`${row.dataset.historyUrl}?days=7`, {
                    headers: {
                        Accept: 'application/json'
                    }
                });
                const result = await response.json();
                if (!response.ok) {
                    throw new Error(result.message || 'Riwayat saldo tidak dapat dimuat.');
                }

                if (!result.data?.length) {
                    historyMessage.textContent = 'Belum ada riwayat penarikan untuk TID ini dalam 7 hari terakhir.';
                    return;
                }

                historyMessage.textContent = `Menampilkan ${result.count} catatan harian (satuan lembar).`;
                const formatLembar = value => new Intl.NumberFormat('id-ID').format(value);
                const hasSelisih = result.data.some(item => item.selisih_lmb !== undefined && item.selisih_lmb !== null);
                const datasets = [
                    {
                        label: 'Akumulasi LMB Ditarik (Lembar)',
                        data: result.data.map(item => item.total_lmb),
                        borderColor: '#2563eb',
                        backgroundColor: 'rgba(37, 99, 235, 0.12)',
                        fill: true,
                        tension: 0.25,
                        pointRadius: 4,
                        pointHoverRadius: 6
                    }
                ];
                if (hasSelisih) {
                    datasets.unshift({
                        label: 'Penarikan Harian (Lembar)',
                        data: result.data.map(item => item.selisih_lmb ?? 0),
                        borderColor: '#ea580c',
                        backgroundColor: 'rgba(234, 88, 12, 0.18)',
                        fill: false,
                        tension: 0.25,
                        pointRadius: 4,
                        pointHoverRadius: 6
                    });
                }

                balanceHistoryChart = new Chart(historyCanvas, {
                    type: 'line',
                    data: {
                        labels: result.data.map(item => item.tanggal),
                        datasets
                    },
                    options: {
                        maintainAspectRatio: false,
                        interaction: {
                            intersect: false,
                            mode: 'index'
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                ticks: {
                                    callback: value => `${formatLembar(value)} lmb`
                                }
                            }
                        },
                        plugins: {
                            tooltip: {
                                callbacks: {
                                    label: context => ` ${context.dataset.label}: ${formatLembar(context.raw)} Lembar`
                                }
                            },
                            legend: {
                                display: datasets.length > 1
                            }
                        }
                    }
                });
            } catch (error) {
                historyMessage.textContent = error.message || 'Terjadi kesalahan saat memuat riwayat saldo.';
            }
        }

        function closeHistory() {
            historyModal.classList.add('hidden');
            historyModal.classList.remove('flex');
            if (balanceHistoryChart) {
                balanceHistoryChart.destroy();
                balanceHistoryChart = null;
            }
            lastFocusedRow?.focus();
        }

        document.getElementById('closeHistory').addEventListener('click', closeHistory);
        historyModal.addEventListener('click', event => {
            if (event.target === historyModal) closeHistory();
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && !historyModal.classList.contains('hidden')) {
                closeHistory();
            }
        });
        document.getElementById('tableBody')?.addEventListener('click', event => {
            const row = event.target.closest('tr[data-history-url]');
            if (row) openHistory(row);
        });
        document.getElementById('tableBody')?.addEventListener('keydown', event => {
            const row = event.target.closest('tr[data-history-url]');
            if (row && (event.key === 'Enter' || event.key === ' ')) {
                event.preventDefault();
                openHistory(row);
            }
        });

        const pageSize = 50;
        let currentPage = 1;

        function renderTablePage(resetPage = false) {
            const tbody = document.getElementById('tableBody');
            if (!tbody) return;

            if (resetPage) currentPage = 1;

            const search = document.getElementById('searchInput').value.trim().toLowerCase();
            const status = document.getElementById('filterStatus').value;
            const spike = document.getElementById('filterSpike')?.value ?? 'all';
            const rows = Array.from(tbody.querySelectorAll('tr'));
            const matchingRows = rows.filter(row => {
                const tid = row.querySelector('td:nth-child(2)')?.textContent.toLowerCase() ?? '';
                const rowStatus = row.dataset.status ?? '';
                const rowSpike = row.dataset.spike ?? 'normal';
                return (
                    tid.includes(search)
                    && (status === 'all' || rowStatus === status)
                    && (spike === 'all' || rowSpike === spike)
                );
            });
            const totalPages = Math.ceil(matchingRows.length / pageSize);
            currentPage = Math.min(currentPage, Math.max(totalPages, 1));

            const firstIndex = (currentPage - 1) * pageSize;
            const pageRows = new Set(matchingRows.slice(firstIndex, firstIndex + pageSize));
            rows.forEach(row => {
                row.style.display = pageRows.has(row) ? '' : 'none';
            });

            const firstItem = matchingRows.length === 0 ? 0 : firstIndex + 1;
            const lastItem = Math.min(firstIndex + pageSize, matchingRows.length);
            document.getElementById('rowCount').textContent =
                `Menampilkan ${firstItem}–${lastItem} dari ${matchingRows.length} ATM`;
            document.getElementById('pageInfo').textContent =
                `Halaman ${totalPages === 0 ? 0 : currentPage} dari ${totalPages}`;
            document.getElementById('previousPage').disabled = currentPage <= 1;
            document.getElementById('nextPage').disabled = currentPage >= totalPages;
        }

        function filterTable() {
            renderTablePage(true);
        }

        document.getElementById('previousPage')?.addEventListener('click', () => {
            if (currentPage > 1) {
                currentPage--;
                renderTablePage();
            }
        });
        document.getElementById('nextPage')?.addEventListener('click', () => {
            currentPage++;
            renderTablePage();
        });
        renderTablePage();

        const spikePageSize = 50;
        let currentSpikePage = 1;

        function renderSpikePage() {
            const tbody = document.getElementById('spikeTableBody');
            if (!tbody) return;

            const rows = Array.from(tbody.querySelectorAll('tr'));
            const riskLevel = document.getElementById('spikeRiskFilter').value;
            const matchingRows = rows.filter(row =>
                riskLevel === 'all' || row.dataset.riskLevel === riskLevel
            );
            const totalPages = Math.ceil(matchingRows.length / spikePageSize);
            currentSpikePage = Math.min(currentSpikePage, Math.max(totalPages, 1));

            const firstIndex = (currentSpikePage - 1) * spikePageSize;
            const visibleRows = new Set(matchingRows.slice(firstIndex, firstIndex + spikePageSize));
            rows.forEach(row => {
                row.style.display = visibleRows.has(row) ? '' : 'none';
            });

            const firstItem = matchingRows.length === 0 ? 0 : firstIndex + 1;
            const lastItem = Math.min(firstIndex + spikePageSize, matchingRows.length);
            document.getElementById('spikeRowCount').textContent =
                `Menampilkan ${firstItem}–${lastItem} dari ${matchingRows.length} indikasi`;
            document.getElementById('spikePageInfo').textContent =
                `Halaman ${totalPages === 0 ? 0 : currentSpikePage} dari ${totalPages}`;
            document.getElementById('spikePreviousPage').disabled = currentSpikePage <= 1;
            document.getElementById('spikeNextPage').disabled = currentSpikePage >= totalPages;
        }

        document.getElementById('spikeRiskFilter')?.addEventListener('change', () => {
            currentSpikePage = 1;
            renderSpikePage();
        });
        document.getElementById('spikePreviousPage')?.addEventListener('click', () => {
            if (currentSpikePage > 1) {
                currentSpikePage--;
                renderSpikePage();
            }
        });
        document.getElementById('spikeNextPage')?.addEventListener('click', () => {
            currentSpikePage++;
            renderSpikePage();
        });
        renderSpikePage();

        let sortDir = {};

        function sortTable(colIndex) {
            const tbody = document.getElementById('tableBody');
            const rows = Array.from(tbody.querySelectorAll('tr'));
            const dir = (sortDir[colIndex] = !(sortDir[colIndex] ?? false));

            rows.sort((a, b) => {
                const aText = a.querySelector(`td:nth-child(${colIndex + 1})`)?.textContent.trim() ?? '';
                const bText = b.querySelector(`td:nth-child(${colIndex + 1})`)?.textContent.trim() ?? '';
                const aNum = parseFloat(aText.replace(/[^0-9.-]/g, ''));
                const bNum = parseFloat(bText.replace(/[^0-9.-]/g, ''));

                if (!isNaN(aNum) && !isNaN(bNum)) return dir ? aNum - bNum : bNum - aNum;
                return dir ? aText.localeCompare(bText) : bText.localeCompare(aText);
            });

            rows.forEach(r => tbody.appendChild(r));
            renderTablePage(true);
        }
    </script>
</body>

</html>