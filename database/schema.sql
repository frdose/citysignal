-- CitySignal database schema, written by run_citysignal_database_import.py

CREATE TABLE "agent_decisions" ("run_id" TEXT, "problem_id" TEXT, "group_id" TEXT, "scope" TEXT, "decision_id" TEXT, "decision" TEXT, "risk_level" TEXT, "review_role" TEXT, "assessment" TEXT, "verified_summary" TEXT, "signals" TEXT, "evidence_ids" TEXT, "agent_reasoning" TEXT, "status" TEXT, "execution" TEXT, "upstream_problem_id" TEXT, "upstream_run_id" TEXT, "agent_status" TEXT, "agent_turns" INTEGER, "review_priority_rank" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("run_id", "decision_id"));

CREATE TABLE "budget_agency_year" ("fiscal_year" INTEGER, "citysignal_agency" TEXT, "budget_line_records" INTEGER, "adopted_budget_amount" INTEGER, "current_modified_budget_amount" INTEGER, "financial_plan_amount" INTEGER, "adopted_budget_positions" INTEGER, "current_modified_budget_positions" INTEGER, "financial_plan_positions" INTEGER, "adopted_contracts" INTEGER, "current_modified_contracts" INTEGER, "financial_plan_contracts" INTEGER, "financial_plan_savings_records" INTEGER, "negative_modified_budget_records" INTEGER, "zero_modified_budget_records" INTEGER, "budget_change_amount" INTEGER, "budget_change_pct" REAL, "current_vs_financial_plan_amount" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("fiscal_year", "citysignal_agency"));

CREATE TABLE "budget_lines" ("publication_date" INTEGER, "fiscal_year" INTEGER, "agency_number" TEXT, "agency_name" TEXT, "unit_appropriation_number" TEXT, "unit_appropriation_name" TEXT, "budget_code_number" TEXT, "budget_code_name" TEXT, "object_class_number" TEXT, "object_class_name" TEXT, "object_code" TEXT, "object_code_name" TEXT, "personal_service_other_than_personal_service_indicator" TEXT, "financial_plan_savings_flag" TEXT, "adopted_budget_amount" INTEGER, "current_modified_budget_amount" INTEGER, "financial_plan_amount" INTEGER, "adopted_budget_position" INTEGER, "current_modified_budget_position" INTEGER, "financial_plan_position" INTEGER, "adopted_budget_number_of_contracts" INTEGER, "current_modified_budget_number_of_contracts" INTEGER, "financial_plan_number_of_contracts" INTEGER, "responsibility_center_code" TEXT, "responsibility_center_name" TEXT, "intra_city_purchase_code" TEXT, "publication_date_parsed" TEXT, "citysignal_agency" TEXT, "budget_service_type" TEXT, "is_financial_plan_savings" INTEGER, "budget_change_amount" INTEGER, "budget_change_pct" REAL, "current_vs_financial_plan_amount" INTEGER, "is_negative_current_modified_budget" INTEGER, "is_zero_current_modified_budget" INTEGER, "has_responsibility_center" INTEGER, "has_intra_city_purchase_code" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "customer_satisfaction_monthly" ("year" INTEGER, "month" INTEGER, "year_month" TEXT, "survey_responses" INTEGER, "avg_overall_satisfaction" REAL, "avg_wait_time_rating" REAL, "avg_agent_customer_service" REAL, "avg_agent_job_knowledge" REAL, "avg_answer_satisfaction" REAL, "valid_nps_responses" INTEGER, "avg_nps" REAL, "promoters" INTEGER, "detractors" INTEGER, "avg_survey_duration_seconds" REAL, "promoter_rate_pct" REAL, "detractor_rate_pct" REAL, "nps_score" REAL, "is_citysignal_core_period" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("year_month"));

CREATE TABLE "customer_satisfaction_responses" ("year" INTEGER, "campaign" TEXT, "channel" TEXT, "survey_type" TEXT, "start_time" TEXT, "completion_time" TEXT, "survey_language" TEXT, "overall_satisfaction" TEXT, "wait_time" TEXT, "agent_customer_service" TEXT, "agent_job_knowledge" TEXT, "answer_satisfaction" TEXT, "nps" INTEGER, "overall_satisfaction_original" TEXT, "overall_satisfaction_normalized" TEXT, "overall_satisfaction_score" INTEGER, "wait_time_original" TEXT, "wait_time_normalized" TEXT, "wait_time_score" INTEGER, "agent_customer_service_original" TEXT, "agent_customer_service_normalized" TEXT, "agent_customer_service_score" INTEGER, "agent_job_knowledge_original" TEXT, "agent_job_knowledge_normalized" TEXT, "agent_job_knowledge_score" INTEGER, "answer_satisfaction_original" TEXT, "answer_satisfaction_normalized" TEXT, "answer_satisfaction_score" INTEGER, "has_nonstandard_rating" INTEGER, "nps_score" REAL, "has_nps" INTEGER, "nps_category" TEXT, "is_citysignal_core_period" INTEGER, "start_time_parsed" TEXT, "completion_time_parsed" TEXT, "survey_duration_seconds" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "detected_problems" ("run_id" TEXT, "problem_id" TEXT, "scope" TEXT, "group_id" TEXT, "signals" TEXT, "evidence_ids" TEXT, "limitations" TEXT, "status" TEXT, "explanation_status" TEXT, "risk_indicators" TEXT, "verified_explanation" TEXT, "ai_interpretation" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id), "coordination" TEXT, PRIMARY KEY ("run_id", "problem_id"));

CREATE TABLE documents (
    file_id INTEGER PRIMARY KEY REFERENCES files(file_id),
    run_id TEXT,
    format TEXT NOT NULL CHECK (format IN ('json', 'text')),
    content TEXT NOT NULL
);

CREATE TABLE "facilities" ("uid" TEXT, "facname" TEXT, "address" TEXT, "city" TEXT, "boro" TEXT, "borocode" INTEGER, "zipcode" TEXT, "latitude" REAL, "longitude" REAL, "xcoord" REAL, "ycoord" REAL, "bin" TEXT, "bbl" TEXT, "cd" INTEGER, "council" INTEGER, "ct2010" TEXT, "ct2020" TEXT, "nta2010" TEXT, "nta2020" TEXT, "facgroup" TEXT, "facsubgrp" TEXT, "factype" TEXT, "capacity" INTEGER, "optype" TEXT, "opname" TEXT, "opabbrev" TEXT, "overlevel" TEXT, "overagency" TEXT, "overabbrev" TEXT, "datasource" TEXT, "facdomain" TEXT, "schooldist" INTEGER, "policeprct" INTEGER, "servarea" TEXT, "geometry" TEXT, "addressnum" TEXT, "streetname" TEXT, "captype" TEXT, "borough_analysis" TEXT, "is_unknown_borough" INTEGER, "has_valid_geo" INTEGER, "latitude_analysis" REAL, "longitude_analysis" REAL, "capacity_numeric" INTEGER, "has_usable_capacity" INTEGER, "capacity_analysis" REAL, "citysignal_agency" TEXT, "is_citysignal_core_agency" INTEGER, "has_facility_name" INTEGER, "has_address" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("uid"));

CREATE TABLE "facilities_agency_borough" ("citysignal_agency" TEXT, "borough_analysis" TEXT, "facility_count" INTEGER, "valid_geo_facilities" INTEGER, "usable_capacity_facilities" INTEGER, "facilities_with_name" INTEGER, "facilities_with_address" INTEGER, "valid_geo_rate_pct" REAL, "usable_capacity_rate_pct" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("citysignal_agency", "borough_analysis"));

CREATE TABLE "facilities_capacity_by_type" ("citysignal_agency" TEXT, "borough_analysis" TEXT, "captype" TEXT, "facilities_with_capacity" TEXT, "total_capacity" TEXT, "avg_capacity" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE files (
    file_id INTEGER PRIMARY KEY,
    root TEXT NOT NULL CHECK (root IN ('data', 'project')),
    path TEXT NOT NULL,
    kind TEXT NOT NULL,
    run_id TEXT,
    bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    modified_utc TEXT,
    status TEXT NOT NULL CHECK (status IN ('imported', 'referenced', 'failed')),
    target_table TEXT,
    rows INTEGER,
    note TEXT,
    imported_at_utc TEXT NOT NULL,
    UNIQUE (root, path)
);

CREATE TABLE "forecast_actuals" ("run_id" TEXT, "level" TEXT, "timestamp" TEXT, "actual" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "forecast_backtests" ("run_id" TEXT, "timestamp" TEXT, "actual" REAL, "prediction" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "forecast_model_comparison" ("run_id" TEXT, "model" TEXT, "status" TEXT, "selected" INTEGER, "error" TEXT, "validation_mae_mean" REAL, "validation_mae_std" REAL, "validation_rmse_mean" REAL, "validation_rmse_std" REAL, "validation_smape_mean" REAL, "validation_smape_std" REAL, "test_mae" REAL, "test_rmse" REAL, "test_smape" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "forecast_predictions" ("run_id" TEXT, "level" TEXT, "group_name" TEXT, "model" TEXT, "timestamp" TEXT, "prediction" REAL, "reconciled_prediction" REAL, "lower_95" REAL, "upper_95" REAL, "interval_method" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "forecast_reconciliation_checks" ("run_id" TEXT, "timestamp" TEXT, "agency" REAL, "borough_analysis" REAL, "borough_analysis_x_agency" REAL, "citywide" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE import_log (
    import_id INTEGER PRIMARY KEY,
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    summary_json TEXT
);

CREATE TABLE "model_versions" ("version_id" TEXT, "model_name" TEXT, "created_at_utc" TEXT, "forecast_origin" TEXT, "training_observations" INTEGER, "training_start" TEXT, "training_end" TEXT, "forecast_horizon" INTEGER, "test_mae" REAL, "test_rmse" REAL, "test_smape" REAL, "target_column" TEXT, "selection_rationale" TEXT, "promotion_reason" TEXT, "deployment_event" TEXT, "model_file" TEXT, "metadata" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("version_id"));

CREATE TABLE "multilevel_model_selection" ("run_id" TEXT, "level" TEXT, "group_name" TEXT, "status" TEXT, "observations" REAL, "model" TEXT, "validation_mae" REAL, "validation_smape" REAL, "test_mae" REAL, "test_smape" REAL, "error" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE pipeline_runs (
    run_id TEXT PRIMARY KEY,
    run_type TEXT NOT NULL,
    folder TEXT NOT NULL,
    created_at_utc TEXT,
    status TEXT NOT NULL,
    scope TEXT,
    summary TEXT,
    details_json TEXT,
    source_file_id INTEGER REFERENCES files(file_id)
);

CREATE TABLE "problem_evidence" ("run_id" TEXT, "evidence_id" TEXT, "source_id" TEXT, "locator" TEXT, "kind" TEXT, "value" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("run_id", "evidence_id"));

CREATE TABLE "problem_sources" ("run_id" TEXT, "source_id" TEXT, "path" TEXT, "sha256" TEXT, "bytes" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("run_id", "source_id"));

CREATE TABLE "registry_forecast_runs" ("registry" TEXT, "run_id" TEXT, "started_at" TEXT, "completed_at" TEXT, "status" TEXT, "selected_model" TEXT, "deployed_model" TEXT, "version_id" TEXT, "explanation" TEXT, "result_json" TEXT, "error" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "registry_forecasts" ("registry" TEXT, "forecast_id" INTEGER, "run_id" TEXT, "version_id" TEXT, "forecast_origin" TEXT, "generated_at" TEXT, "target_timestamp" TEXT, "horizon" INTEGER, "prediction" REAL, "lower_95" REAL, "upper_95" REAL, "actual" REAL, "absolute_error" REAL, "squared_error" REAL, "evaluated" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "registry_model_events" ("registry" TEXT, "event_id" INTEGER, "occurred_at" TEXT, "event_type" TEXT, "version_id" TEXT, "details_json" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "registry_model_versions" ("registry" TEXT, "version_id" TEXT, "model_name" TEXT, "artifact_path" TEXT, "created_at" TEXT, "active" INTEGER, "metrics_json" TEXT, "metadata_json" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "registry_monitoring_configurations" ("registry" TEXT, "config_key" TEXT, "interval_minutes" INTEGER, "active" INTEGER, "lease_expires" REAL, "updated_at" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE TABLE "resolution_satisfaction_monthly" ("year" INTEGER, "month" INTEGER, "year_month" TEXT, "agency" TEXT, "complaint_type" TEXT, "borough_analysis" TEXT, "survey_responses" INTEGER, "avg_satisfaction_score" REAL, "satisfied_responses" INTEGER, "dissatisfied_responses" INTEGER, "responses_with_dissatisfaction_reason" INTEGER, "satisfaction_rate_pct" REAL, "dissatisfaction_rate_pct" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("year_month", "agency", "complaint_type", "borough_analysis"));

CREATE TABLE "resolution_satisfaction_responses" ("unique_key" TEXT, "agency" TEXT, "agency_name" TEXT, "complaint_type" TEXT, "descriptor" TEXT, "borough" TEXT, "resolution_description" TEXT, "year" INTEGER, "month" INTEGER, "overall_satisfaction" TEXT, "dissatisfaction_reason" TEXT, "agency_name_original" TEXT, "agency_name_standardized" TEXT, "satisfaction_score" INTEGER, "satisfaction_group" TEXT, "is_dissatisfied" INTEGER, "is_satisfied" INTEGER, "has_dissatisfaction_reason" INTEGER, "year_month" TEXT, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("unique_key"));

CREATE TABLE "service_request_batch_records" ("batch_id" TEXT, "unique_key" TEXT, "created_date" TEXT, "closed_date" TEXT, "agency" TEXT, "agency_name" TEXT, "complaint_type" TEXT, "descriptor" TEXT, "location_type" TEXT, "incident_zip" TEXT, "status" TEXT, "resolution_description" TEXT, "resolution_action_updated_date" TEXT, "borough" TEXT, "open_data_channel_type" TEXT, "latitude" REAL, "longitude" REAL, "latitude_outlier_flag" INTEGER, "longitude_outlier_flag" INTEGER, "latitude_invalid_flag" INTEGER, "longitude_invalid_flag" INTEGER, "invalid_date_order_flag" INTEGER, "closed_without_date_flag" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("batch_id", "unique_key"));

CREATE TABLE "service_requests" ("unique_key" TEXT, "created_date" TEXT, "closed_date" TEXT, "agency" TEXT, "agency_name" TEXT, "complaint_type" TEXT, "descriptor" TEXT, "location_type" TEXT, "incident_zip" TEXT, "status" TEXT, "resolution_description" TEXT, "resolution_action_updated_date" TEXT, "borough" TEXT, "open_data_channel_type" TEXT, "latitude" REAL, "longitude" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("unique_key"));

CREATE TABLE "service_requests_backlog_monthly" ("year" INTEGER, "month" INTEGER, "year_month" TEXT, "agency" TEXT, "complaint_type" TEXT, "borough_analysis" TEXT, "opened_requests" INTEGER, "closed_requests" INTEGER, "open_backlog_month_end" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("year_month", "agency", "complaint_type", "borough_analysis"));

CREATE TABLE "service_requests_backlog_monthly_provisional" ("as_of" TEXT, "year" INTEGER, "month" INTEGER, "year_month" TEXT, "agency" TEXT, "complaint_type" TEXT, "borough_analysis" TEXT, "opened_requests" INTEGER, "closed_requests" INTEGER, "open_backlog_month_end" INTEGER, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("as_of", "year_month", "agency", "complaint_type", "borough_analysis"));

CREATE TABLE "service_requests_monthly" ("year" INTEGER, "month" INTEGER, "year_month" TEXT, "agency" TEXT, "complaint_type" TEXT, "borough_analysis" TEXT, "service_requests" INTEGER, "closed_status_requests" INTEGER, "requests_with_closed_date" INTEGER, "valid_resolution_time_requests" INTEGER, "closure_rate_pct" REAL, "closed_date_rate_pct" REAL, "avg_resolution_hours" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("year_month", "agency", "complaint_type", "borough_analysis"));

CREATE TABLE "service_resolution_monthly" ("year" INTEGER, "month" INTEGER, "year_month" TEXT, "agency" TEXT, "complaint_type" TEXT, "borough" TEXT, "is_core_borough" INTEGER, "service_requests" INTEGER, "closed_status_requests" INTEGER, "unresolved_status_requests" INTEGER, "requests_with_closed_date" INTEGER, "valid_resolution_time_requests" INTEGER, "closure_rate_pct" REAL, "closed_date_rate_pct" REAL, "avg_resolution_hours" REAL, "survey_responses" INTEGER, "avg_satisfaction_score" REAL, "satisfied_responses" INTEGER, "dissatisfied_responses" INTEGER, "responses_with_dissatisfaction_reason" INTEGER, "satisfaction_rate_pct" REAL, "dissatisfaction_rate_pct" REAL, "satisfaction_balance_pct" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id), PRIMARY KEY ("year_month", "agency", "complaint_type", "borough"));

CREATE TABLE "trend_anomaly_results" ("run_id" TEXT, "analysis" TEXT, "metric" TEXT, "metric_label" TEXT, "priority" TEXT, "group_id" TEXT, "level" TEXT, "classification" TEXT, "latest_month" TEXT, "recent_values" TEXT, "recent_counts" TEXT, "baseline_yoy_growth_pct" REAL, "recent_yoy_growth_pct" TEXT, "recent_deviation_pct" TEXT, "recent_z_scores" TEXT, "excess_vs_expected_last_3_months" REAL, "baseline_satisfied_pct" REAL, "baseline_responses" REAL, "recent_satisfied_pct" TEXT, "recent_responses" TEXT, "recent_change_pp" TEXT, "recent_pooled_change_pp" REAL, "last_6_vs_year_earlier_pp" REAL, "last_6_vs_year_earlier_z" REAL, "sample_caution" TEXT, "error" TEXT, "data_through" TEXT, "individual_score_sd" REAL, "months_skipped_small_sample" TEXT, "baseline_score" REAL, "latest_score" REAL, "latest_change_points" REAL, "latest_responses" REAL, "latest_z" REAL, "recent_scores" TEXT, "last_6_vs_previous_6_points" REAL, "last_6_vs_previous_6_z" REAL, source_file_id INTEGER NOT NULL REFERENCES files(file_id));

CREATE INDEX "ix_agent_decisions_problem_id" ON "agent_decisions"("problem_id");

CREATE INDEX "ix_agent_decisions_risk_level" ON "agent_decisions"("risk_level");

CREATE INDEX "ix_agent_decisions_source" ON "agent_decisions"(source_file_id);

CREATE INDEX "ix_budget_agency_year_source" ON "budget_agency_year"(source_file_id);

CREATE INDEX "ix_budget_lines_source" ON "budget_lines"(source_file_id);

CREATE INDEX "ix_customer_satisfaction_monthly_source" ON "customer_satisfaction_monthly"(source_file_id);

CREATE INDEX "ix_customer_satisfaction_responses_source" ON "customer_satisfaction_responses"(source_file_id);

CREATE INDEX "ix_detected_problems_source" ON "detected_problems"(source_file_id);

CREATE INDEX "ix_facilities_agency_borough_source" ON "facilities_agency_borough"(source_file_id);

CREATE INDEX "ix_facilities_capacity_by_type_source" ON "facilities_capacity_by_type"(source_file_id);

CREATE INDEX "ix_facilities_source" ON "facilities"(source_file_id);

CREATE INDEX "ix_forecast_actuals_run_id" ON "forecast_actuals"("run_id");

CREATE INDEX "ix_forecast_actuals_run_id_timestamp" ON "forecast_actuals"("run_id", "timestamp");

CREATE INDEX "ix_forecast_actuals_source" ON "forecast_actuals"(source_file_id);

CREATE INDEX "ix_forecast_backtests_run_id" ON "forecast_backtests"("run_id");

CREATE INDEX "ix_forecast_backtests_source" ON "forecast_backtests"(source_file_id);

CREATE INDEX "ix_forecast_model_comparison_run_id" ON "forecast_model_comparison"("run_id");

CREATE INDEX "ix_forecast_model_comparison_source" ON "forecast_model_comparison"(source_file_id);

CREATE INDEX "ix_forecast_predictions_run_id" ON "forecast_predictions"("run_id");

CREATE INDEX "ix_forecast_predictions_run_id_timestamp" ON "forecast_predictions"("run_id", "timestamp");

CREATE INDEX "ix_forecast_predictions_source" ON "forecast_predictions"(source_file_id);

CREATE INDEX "ix_forecast_reconciliation_checks_run_id" ON "forecast_reconciliation_checks"("run_id");

CREATE INDEX "ix_forecast_reconciliation_checks_run_id_timestamp" ON "forecast_reconciliation_checks"("run_id", "timestamp");

CREATE INDEX "ix_forecast_reconciliation_checks_source" ON "forecast_reconciliation_checks"(source_file_id);

CREATE INDEX "ix_model_versions_source" ON "model_versions"(source_file_id);

CREATE INDEX "ix_multilevel_model_selection_run_id" ON "multilevel_model_selection"("run_id");

CREATE INDEX "ix_multilevel_model_selection_source" ON "multilevel_model_selection"(source_file_id);

CREATE INDEX ix_pipeline_runs_type ON pipeline_runs(run_type, created_at_utc);

CREATE INDEX "ix_problem_evidence_source" ON "problem_evidence"(source_file_id);

CREATE INDEX "ix_problem_sources_source" ON "problem_sources"(source_file_id);

CREATE INDEX "ix_registry_forecast_runs_source" ON "registry_forecast_runs"(source_file_id);

CREATE INDEX "ix_registry_forecasts_source" ON "registry_forecasts"(source_file_id);

CREATE INDEX "ix_registry_model_events_source" ON "registry_model_events"(source_file_id);

CREATE INDEX "ix_registry_model_versions_source" ON "registry_model_versions"(source_file_id);

CREATE INDEX "ix_registry_monitoring_configurations_source" ON "registry_monitoring_configurations"(source_file_id);

CREATE INDEX "ix_resolution_satisfaction_monthly_agency_borough_analysis" ON "resolution_satisfaction_monthly"("agency", "borough_analysis");

CREATE INDEX "ix_resolution_satisfaction_monthly_source" ON "resolution_satisfaction_monthly"(source_file_id);

CREATE INDEX "ix_resolution_satisfaction_monthly_year_month" ON "resolution_satisfaction_monthly"("year_month");

CREATE INDEX "ix_resolution_satisfaction_responses_agency_complaint_type_borough" ON "resolution_satisfaction_responses"("agency", "complaint_type", "borough");

CREATE INDEX "ix_resolution_satisfaction_responses_source" ON "resolution_satisfaction_responses"(source_file_id);

CREATE INDEX "ix_resolution_satisfaction_responses_year_month" ON "resolution_satisfaction_responses"("year_month");

CREATE INDEX "ix_service_request_batch_records_agency_complaint_type_borough" ON "service_request_batch_records"("agency", "complaint_type", "borough");

CREATE INDEX "ix_service_request_batch_records_created_date" ON "service_request_batch_records"("created_date");

CREATE INDEX "ix_service_request_batch_records_source" ON "service_request_batch_records"(source_file_id);

CREATE INDEX "ix_service_request_batch_records_unique_key" ON "service_request_batch_records"("unique_key");

CREATE INDEX "ix_service_requests_agency_complaint_type_borough" ON "service_requests"("agency", "complaint_type", "borough");

CREATE INDEX "ix_service_requests_backlog_monthly_agency_borough_analysis" ON "service_requests_backlog_monthly"("agency", "borough_analysis");

CREATE INDEX "ix_service_requests_backlog_monthly_provisional_agency_borough_analysis" ON "service_requests_backlog_monthly_provisional"("agency", "borough_analysis");

CREATE INDEX "ix_service_requests_backlog_monthly_provisional_source" ON "service_requests_backlog_monthly_provisional"(source_file_id);

CREATE INDEX "ix_service_requests_backlog_monthly_provisional_year_month" ON "service_requests_backlog_monthly_provisional"("year_month");

CREATE INDEX "ix_service_requests_backlog_monthly_source" ON "service_requests_backlog_monthly"(source_file_id);

CREATE INDEX "ix_service_requests_backlog_monthly_year_month" ON "service_requests_backlog_monthly"("year_month");

CREATE INDEX "ix_service_requests_created_date" ON "service_requests"("created_date");

CREATE INDEX "ix_service_requests_monthly_agency_borough_analysis" ON "service_requests_monthly"("agency", "borough_analysis");

CREATE INDEX "ix_service_requests_monthly_source" ON "service_requests_monthly"(source_file_id);

CREATE INDEX "ix_service_requests_monthly_year_month" ON "service_requests_monthly"("year_month");

CREATE INDEX "ix_service_requests_source" ON "service_requests"(source_file_id);

CREATE INDEX "ix_service_resolution_monthly_agency_complaint_type_borough" ON "service_resolution_monthly"("agency", "complaint_type", "borough");

CREATE INDEX "ix_service_resolution_monthly_source" ON "service_resolution_monthly"(source_file_id);

CREATE INDEX "ix_service_resolution_monthly_year_month" ON "service_resolution_monthly"("year_month");

CREATE INDEX "ix_trend_anomaly_results_run_id" ON "trend_anomaly_results"("run_id");

CREATE INDEX "ix_trend_anomaly_results_source" ON "trend_anomaly_results"(source_file_id);
