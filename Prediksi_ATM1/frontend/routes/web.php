<?php

use App\Http\Controllers\DashboardController;
use Illuminate\Support\Facades\Route;

Route::get('/', [DashboardController::class, 'index'])->name('dashboard');
Route::get('/api/atm/{tid}/history', [DashboardController::class, 'history'])->name('atm.history');
Route::get('/api/atm/{tid}/projection', [DashboardController::class, 'projection'])->name('atm.projection');
