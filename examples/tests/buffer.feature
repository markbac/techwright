# Acceptance tests named by the requirements of docs/requirements: their traceability page lists this file.
Feature: Keep readings while the network is down (FR-001)

  Scenario: No reading is lost in an hour without the network
    Given the node takes a reading every minute
    And the network is down for one hour
    When the network is back
    Then the cloud platform has all 60 readings, oldest first
