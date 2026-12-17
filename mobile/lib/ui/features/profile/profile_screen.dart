import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/fl_widgets.dart';
import '../../state/app_state.dart';

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final fl = context.fl;
    final tasks = state.compliance?.tasks ?? const [];
    final endorsements = state.compliance?.endorsements ?? const [];

    return Scaffold(
      appBar: AppBar(title: const Text('Profile & Compliance')),
      body: RefreshIndicator(
        color: fl.ink,
        backgroundColor: fl.lime,
        onRefresh: () => state.refreshCompliance(sync: true),
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
          children: [
            FlCard(
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 24,
                    backgroundColor: fl.lime,
                    child: Text(
                      state.userName.isNotEmpty
                          ? state.userName[0].toUpperCase()
                          : 'F',
                      style: TextStyle(
                        color: fl.onLime,
                        fontWeight: FontWeight.w800,
                        fontSize: 18,
                      ),
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          state.userName,
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                            color: fl.ink,
                          ),
                        ),
                        Text(
                          state.userEmail,
                          style: TextStyle(fontSize: 12, color: fl.muted),
                        ),
                      ],
                    ),
                  ),
                  StatusBadge(
                    status: state.onboarding?.kycStatus ?? 'not_started',
                  ),
                ],
              ),
            ),
            const SizedBox(height: 22),

            Text(
              'Verification & RFIs',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: fl.ink,
              ),
            ),
            const SizedBox(height: 10),
            if (tasks.isEmpty)
              FlCard(
                child: Row(
                  children: [
                    Icon(Icons.verified_user_outlined, color: fl.success),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        'All compliance checks and RFIs are up to date.',
                        style: TextStyle(color: fl.muted, fontSize: 13),
                      ),
                    ),
                  ],
                ),
              )
            else
              for (final task in tasks) ...[
                FlCard(
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              task.presetCode ?? task.kind,
                              style: TextStyle(
                                fontWeight: FontWeight.w700,
                                color: fl.ink,
                              ),
                            ),
                            const SizedBox(height: 4),
                            StatusBadge(status: task.status),
                          ],
                        ),
                      ),
                      if (task.status == 'pending' ||
                          task.status == 'incomplete' ||
                          task.status == 'action_required')
                        FlPillButton(
                          label: 'Respond',
                          onPressed: () async {
                            try {
                              final url = task.informationRequestId != null
                                  ? await state.api.getRfiLink(
                                      task.informationRequestId!,
                                    )
                                  : await state.api.getSubmissionLink(
                                      task.submissionId,
                                    );
                              if (url != null && url.isNotEmpty) {
                                await launchUrl(
                                  Uri.parse(url),
                                  mode: LaunchMode.inAppBrowserView,
                                );
                              }
                            } catch (e) {
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  SnackBar(content: Text(e.toString())),
                                );
                              }
                            }
                          },
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
              ],

            if (endorsements.isNotEmpty) ...[
              const SizedBox(height: 14),
              Text(
                'Rail Endorsements',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: fl.ink,
                ),
              ),
              const SizedBox(height: 10),
              FlCard(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Column(
                  children: [
                    for (var i = 0; i < endorsements.length; i++) ...[
                      ListTile(
                        title: Text(
                          endorsements[i].code,
                          style: TextStyle(
                            fontWeight: FontWeight.w600,
                            color: fl.ink,
                          ),
                        ),
                        trailing: StatusBadge(status: endorsements[i].status),
                      ),
                      if (i < endorsements.length - 1) const Divider(),
                    ],
                  ],
                ),
              ),
            ],

            const SizedBox(height: 22),
            Text(
              'Preferences',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: fl.ink,
              ),
            ),
            const SizedBox(height: 10),
            FlCard(
              padding: EdgeInsets.zero,
              child: Column(
                children: [
                  SwitchListTile(
                    title: Text(
                      'Dark Mode',
                      style: TextStyle(
                        fontWeight: FontWeight.w600,
                        color: fl.ink,
                      ),
                    ),
                    value: state.themeMode == ThemeMode.dark,
                    onChanged: (_) => state.toggleThemeMode(),
                  ),
                  const Divider(),
                  ListTile(
                    leading: Icon(Icons.logout_rounded, color: fl.danger),
                    title: Text(
                      'Sign Out',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        color: fl.danger,
                      ),
                    ),
                    onTap: () => state.signOut(),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
