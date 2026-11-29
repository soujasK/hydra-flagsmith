@local-evaluation
Feature: Matching a segment applies its override

  Scenario: Matching identity receives checkout override
    Given a Flagsmith environment
    And the SDK evaluates flags locally
    And the environment has the following features:
      | feature | enabled | value |
      | checkout | false | "false" |
    And a segment "hydra_match" where trait "foo" equals "bar"
    And segment "hydra_match" overrides feature "checkout" with enabled true and value "segment-value"
    When the application gets the flags for identity "synthetic-reviewer" with traits:
      | trait | value |
      | foo | "bar" |
    Then the application receives the following flags:
      | feature | enabled | value |
      | checkout | true | "segment-value" |
