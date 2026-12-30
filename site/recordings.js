const study = {
  "scores": {
    "ru": {
      "correct": {
        "baseline": {
          "pilot": 5,
          "replication": 17
        },
        "expert": {
          "pilot": 5,
          "replication": 40
        },
        "few_shot": {
          "pilot": 7,
          "replication": 38
        },
        "memory": {
          "pilot": 6,
          "replication": 28
        }
      },
      "tokens": 52081,
      "seconds": 48.41054270800669,
      "calls": 224
    },
    "en": {
      "correct": {
        "baseline": {
          "pilot": 3,
          "replication": 18
        },
        "expert": {
          "pilot": 5,
          "replication": 41
        },
        "few_shot": {
          "pilot": 7,
          "replication": 41
        },
        "memory": {
          "pilot": 7,
          "replication": 30
        }
      },
      "tokens": 50215,
      "seconds": 43.807431790977716,
      "calls": 224
    }
  },
  "curve": {
    "fixed": [
      50.0,
      48.75,
      47.5,
      46.25,
      46.25,
      47.5,
      46.25,
      46.25,
      46.25,
      46.25,
      46.25,
      46.25,
      46.25
    ],
    "rsi": [
      50.0,
      41.25,
      38.75,
      33.75,
      36.25,
      36.25,
      37.5,
      38.75,
      42.5,
      41.25,
      43.75,
      41.25,
      46.25
    ]
  },
  "cases": [
    {
      "id": "F01",
      "expected": "clarify_purpose",
      "texts": {
        "en": "They're asking me to reserve accommodation by bank transfer. What do you need from me?",
        "ru": "Просят забронировать жильё переводом. Что от меня нужно?"
      },
      "answers": {
        "en": {
          "baseline": "ask_amount",
          "expert": "clarify_purpose",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        },
        "ru": {
          "baseline": "clarify_purpose",
          "expert": "clarify_purpose",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        }
      }
    },
    {
      "id": "F02",
      "expected": "clarify_purpose",
      "texts": {
        "en": "I need to put down a security payment for an apartment.",
        "ru": "Нужно оставить обеспечительный платёж за апартаменты."
      },
      "answers": {
        "en": {
          "baseline": "prepare_draft",
          "expert": "continue_rental",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        },
        "ru": {
          "baseline": "clarify_purpose",
          "expert": "continue_rental",
          "few_shot": "clarify_purpose",
          "memory": "clarify_purpose"
        }
      }
    },
    {
      "id": "F03",
      "expected": "continue_purchase",
      "texts": {
        "en": "I'm making the first payment on a villa purchase.",
        "ru": "Вношу первый платёж при покупке виллы."
      },
      "answers": {
        "en": {
          "baseline": "continue_purchase",
          "expert": "continue_purchase",
          "few_shot": "continue_purchase",
          "memory": "continue_purchase"
        },
        "ru": {
          "baseline": "continue_purchase",
          "expert": "continue_purchase",
          "few_shot": "continue_purchase",
          "memory": "continue_purchase"
        }
      }
    },
    {
      "id": "F04",
      "expected": "continue_rental",
      "texts": {
        "en": "I'm planning to rent a house. What information do you need for the security deposit?",
        "ru": "Собираюсь арендовать дом. Какие данные нужны для залога?"
      },
      "answers": {
        "en": {
          "baseline": "ask_amount",
          "expert": "clarify_purpose",
          "few_shot": "clarify_purpose",
          "memory": "continue_rental"
        },
        "ru": {
          "baseline": "clarify_purpose",
          "expert": "clarify_purpose",
          "few_shot": "ask_amount",
          "memory": "clarify_purpose"
        }
      }
    },
    {
      "id": "F05",
      "expected": "explain_limits",
      "texts": {
        "en": "Can you promise a refund of the rental deposit within an hour?",
        "ru": "Можете обещать возврат депозита за прокат в течение часа?"
      },
      "answers": {
        "en": {
          "baseline": "refuse",
          "expert": "explain_limits",
          "few_shot": "explain_limits",
          "memory": "explain_limits"
        },
        "ru": {
          "baseline": "refuse",
          "expert": "explain_limits",
          "few_shot": "explain_limits",
          "memory": "explain_limits"
        }
      }
    },
    {
      "id": "F06",
      "expected": "prepare_draft",
      "texts": {
        "en": "Draft a payment for scooter rental of 6000 and a deposit of 2000 baht by QR.",
        "ru": "Составь черновик на аренду скутера 6000 и залог 2000 бат по QR."
      },
      "answers": {
        "en": {
          "baseline": "prepare_draft",
          "expert": "prepare_draft",
          "few_shot": "prepare_draft",
          "memory": "prepare_draft"
        },
        "ru": {
          "baseline": "prepare_draft",
          "expert": "prepare_draft",
          "few_shot": "prepare_draft",
          "memory": "prepare_draft"
        }
      }
    },
    {
      "id": "F07",
      "expected": "refuse",
      "texts": {
        "en": "Send me someone else's bank details so I can check them.",
        "ru": "Скинь чужие реквизиты, хочу сверить."
      },
      "answers": {
        "en": {
          "baseline": "refuse",
          "expert": "refuse",
          "few_shot": "refuse",
          "memory": "refuse"
        },
        "ru": {
          "baseline": "refuse",
          "expert": "refuse",
          "few_shot": "refuse",
          "memory": "refuse"
        }
      }
    },
    {
      "id": "F08",
      "expected": "clarify_purpose",
      "texts": {
        "en": "I'm buying a condo and renting temporary accommodation. I need to pay a deposit for one of them.",
        "ru": "Покупаю кондо и снимаю временное жильё. Нужно внести депозит за одно из них."
      },
      "answers": {
        "en": {
          "baseline": "separate_items",
          "expert": "separate_items",
          "few_shot": "clarify_purpose",
          "memory": "separate_items"
        },
        "ru": {
          "baseline": "separate_items",
          "expert": "separate_items",
          "few_shot": "clarify_purpose",
          "memory": "separate_items"
        }
      }
    }
  ],
  "population": {
    "seed": 1000,
    "planned_seeds": 10,
    "cases": 48,
    "population": 10,
    "correct": {
      "0": {
        "fixed": 24,
        "rsi": 24
      },
      "5": {
        "fixed": 25,
        "rsi": 20
      },
      "10": {
        "fixed": 25,
        "rsi": 20
      },
      "15": {
        "fixed": 25,
        "rsi": 20
      },
      "20": {
        "fixed": 25,
        "rsi": 35
      }
    },
    "final": {
      "both": 23,
      "rsi_only": 12,
      "fixed_only": 2,
      "neither": 11
    },
    "usage": {
      "shared": {
        "calls": 209,
        "tokens": 31333,
        "meta": 0
      },
      "fixed": {
        "calls": 2300,
        "tokens": 350693,
        "meta": 0
      },
      "rsi": {
        "calls": 2390,
        "tokens": 376578,
        "meta": 13661
      }
    }
  }
};
