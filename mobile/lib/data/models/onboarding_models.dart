class OnboardingStatus {
  const OnboardingStatus({
    this.dueAccountId,
    this.accountType,
    this.country,
    this.category,
    required this.kycStatus,
    required this.tosStatus,
    this.tosUrl,
    this.openTasksCount = 0,
  });

  final String? dueAccountId;
  final String? accountType;
  final String? country;
  final String? category;
  final String kycStatus;
  final String tosStatus;
  final String? tosUrl;
  final int openTasksCount;

  factory OnboardingStatus.fromJson(Map<String, dynamic> json) {
    return OnboardingStatus(
      dueAccountId: json['due_account_id'] as String?,
      accountType: json['account_type'] as String?,
      country: json['country'] as String?,
      category: json['category'] as String?,
      kycStatus: (json['kyc_status'] ?? 'not_started').toString(),
      tosStatus: (json['tos_status'] ?? 'pending').toString(),
      tosUrl: json['tos_url'] as String?,
      openTasksCount: (json['open_tasks_count'] as num?)?.toInt() ?? 0,
    );
  }
}

class OnboardingAccountResponse {
  const OnboardingAccountResponse({
    required this.dueAccountId,
    required this.kycStatus,
    required this.tosStatus,
    this.tosUrl,
    this.kycUrl,
  });

  final String dueAccountId;
  final String kycStatus;
  final String tosStatus;
  final String? tosUrl;
  final String? kycUrl;

  factory OnboardingAccountResponse.fromJson(Map<String, dynamic> json) {
    return OnboardingAccountResponse(
      dueAccountId: (json['due_account_id'] ?? '').toString(),
      kycStatus: (json['kyc_status'] ?? 'not_started').toString(),
      tosStatus: (json['tos_status'] ?? 'pending').toString(),
      tosUrl: json['tos_url'] as String?,
      kycUrl: json['kyc_url'] as String?,
    );
  }
}

class MetaCategory {
  const MetaCategory({required this.code, required this.name});

  final String code;
  final String name;
}

class MetaCountry {
  const MetaCountry({required this.code, required this.name, this.currency});

  final String code;
  final String name;
  final String? currency;
}

class ComplianceTask {
  const ComplianceTask({
    required this.submissionId,
    this.informationRequestId,
    required this.kind,
    this.presetCode,
    this.subjectKind,
    required this.isVideoId,
    required this.attemptNumber,
    required this.status,
  });

  final String submissionId;
  final String? informationRequestId;
  final String kind;
  final String? presetCode;
  final String? subjectKind;
  final bool isVideoId;
  final int attemptNumber;
  final String status;

  factory ComplianceTask.fromJson(Map<String, dynamic> json) {
    return ComplianceTask(
      submissionId: (json['submission_id'] ?? '').toString(),
      informationRequestId: json['information_request_id'] as String?,
      kind: (json['kind'] ?? '').toString(),
      presetCode: json['preset_code'] as String?,
      subjectKind: json['subject_kind'] as String?,
      isVideoId: json['is_video_id'] == true,
      attemptNumber: (json['attempt_number'] as num?)?.toInt() ?? 1,
      status: (json['status'] ?? 'pending').toString(),
    );
  }
}

class EndorsementSummary {
  const EndorsementSummary({required this.code, required this.status});

  final String code;
  final String status;

  factory EndorsementSummary.fromJson(Map<String, dynamic> json) {
    return EndorsementSummary(
      code: (json['code'] ?? '').toString(),
      status: (json['status'] ?? '').toString(),
    );
  }
}

class EndorsementRequestResponse {
  const EndorsementRequestResponse({
    required this.code,
    required this.status,
    this.openSubmissionId,
  });

  final String code;
  final String status;
  final String? openSubmissionId;

  factory EndorsementRequestResponse.fromJson(Map<String, dynamic> json) {
    return EndorsementRequestResponse(
      code: (json['code'] ?? '').toString(),
      status: (json['status'] ?? '').toString(),
      openSubmissionId: json['open_submission_id'] as String?,
    );
  }
}

class ComplianceTasksResponse {
  const ComplianceTasksResponse({
    required this.tasks,
    required this.endorsements,
  });

  final List<ComplianceTask> tasks;
  final List<EndorsementSummary> endorsements;

  factory ComplianceTasksResponse.fromJson(Map<String, dynamic> json) {
    final rawTasks = (json['tasks'] as List?) ?? const [];
    final rawEndorsements = (json['endorsements'] as List?) ?? const [];
    return ComplianceTasksResponse(
      tasks: rawTasks
          .whereType<Map<String, dynamic>>()
          .map(ComplianceTask.fromJson)
          .toList(),
      endorsements: rawEndorsements
          .whereType<Map<String, dynamic>>()
          .map(EndorsementSummary.fromJson)
          .toList(),
    );
  }
}
