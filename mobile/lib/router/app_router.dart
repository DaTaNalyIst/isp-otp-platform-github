// ──────────────────────────────────────────────────────────────
// App Router — GoRouter with auth guard and deep linking
// ──────────────────────────────────────────────────────────────

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../screens/auth/login_screen.dart';
import '../screens/auth/otp_verify_screen.dart';
import '../screens/auth/biometric_screen.dart';
import '../screens/customer/home_screen.dart';
import '../screens/customer/devices_screen.dart';
import '../screens/customer/sessions_screen.dart';
import '../screens/customer/profile_screen.dart';
import '../screens/customer/notifications_screen.dart';
import '../screens/technician/tech_home_screen.dart';
import '../screens/technician/tech_verify_screen.dart';
import '../widgets/scaffold_with_nav.dart';
import '../providers/auth_provider.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final authState = ref.watch(authStateProvider);

  return GoRouter(
    initialLocation: '/login',
    debugLogDiagnostics: false,
    redirect: (context, state) {
      final isAuthenticated = authState.isAuthenticated;
      final isOnAuth = state.matchedLocation.startsWith('/login') ||
          state.matchedLocation.startsWith('/otp') ||
          state.matchedLocation.startsWith('/biometric');

      if (!isAuthenticated && !isOnAuth) return '/login';
      if (isAuthenticated && isOnAuth)   return '/home';
      return null;
    },
    routes: [
      // ── Auth Routes ─────────────────────────────────────────
      GoRoute(
        path: '/login',
        name: 'login',
        builder: (context, state) => const LoginScreen(),
      ),
      GoRoute(
        path: '/otp-verify',
        name: 'otp-verify',
        builder: (context, state) {
          final extra = state.extra as Map<String, dynamic>?;
          return OTPVerifyScreen(
            otpRequestId: extra?['otp_request_id'] ?? '',
            destination: extra?['destination'] ?? '',
            channel: extra?['channel'] ?? 'sms',
          );
        },
      ),
      GoRoute(
        path: '/biometric',
        name: 'biometric',
        builder: (context, state) => const BiometricScreen(),
      ),

      // ── Customer Routes (bottom nav shell) ──────────────────
      ShellRoute(
        builder: (context, state, child) => ScaffoldWithNav(child: child),
        routes: [
          GoRoute(path: '/home', name: 'home', builder: (_, __) => const HomeScreen()),
          GoRoute(path: '/devices', name: 'devices', builder: (_, __) => const DevicesScreen()),
          GoRoute(path: '/sessions', name: 'sessions', builder: (_, __) => const SessionsScreen()),
          GoRoute(path: '/notifications', name: 'notifications', builder: (_, __) => const NotificationsScreen()),
          GoRoute(path: '/profile', name: 'profile', builder: (_, __) => const ProfileScreen()),
        ],
      ),

      // ── Technician Routes ────────────────────────────────────
      GoRoute(path: '/tech/home', name: 'tech-home', builder: (_, __) => const TechHomeScreen()),
      GoRoute(path: '/tech/verify', name: 'tech-verify', builder: (_, __) => const TechVerifyScreen()),
    ],
    errorBuilder: (context, state) => Scaffold(
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.error_outline, size: 48, color: Colors.red),
            const SizedBox(height: 16),
            Text('Page not found: ${state.error}', style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: 16),
            ElevatedButton(
              onPressed: () => context.go('/home'),
              child: const Text('Go Home'),
            ),
          ],
        ),
      ),
    ),
  );
});
